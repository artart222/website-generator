"""Django commerce runtime: behaviour and threat model.

Each "Threat" section reproduces an attack that used to succeed against the
0.2.0 runtime and asserts that it is now rejected:

* T1 forged price      - client sent ``price: 1`` and paid 1.09 for a 3.29M item
* T2 bad quantity      - ``quantity: -5`` produced a negative order total
* T3 forged callback   - unsigned ``GET /payments/callback?status=paid`` paid
* T4 open redirect     - ``success_url=https://evil.example`` was followed
* T5 invalid transition- ``paid -> failed`` raised ValueError (HTTP 500)
* T6 wrong amount      - a gateway confirming a different amount was trusted
* T7 brute force       - unlimited login / checkout attempts
* T8 insecure prod     - production could start without a callback secret
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys

import pytest
from django.test import Client
from wg_runtime.runtime.models import (
    IntegrationOutboxEvent,
    Order,
    PaymentAttempt,
    Product,
    ProductVariant,
)

# Every test in this module gets a clean, isolated database (rolled back after).
pytestmark = pytest.mark.django_db

CALLBACK_SECRET = "test-callback-secret-0123456789abcdef"


# --------------------------------------------------------------------------
# Fixtures and helpers
# --------------------------------------------------------------------------


def _sign(order_id: str, status: str, reference: str) -> str:
    message = f"{order_id}:{status}:{reference}".encode()
    return hmac.new(CALLBACK_SECRET.encode("utf-8"), message, hashlib.sha256).hexdigest()


@pytest.fixture(autouse=True)
def _runtime_settings(settings):
    settings.WG_REQUIRE_SIGNED_CALLBACKS = True
    settings.WG_PAYMENT_CALLBACK_SECRET = CALLBACK_SECRET
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["example.com", ".shop.example"]


@pytest.fixture(autouse=True)
def catalog():
    """Server-side catalog: the ONLY source of prices for checkout."""
    product = Product.objects.create(name="Test Product", slug="test-product")
    return {
        "SKU-001": ProductVariant.objects.create(
            product=product, sku="SKU-001", label="Standard", price="12.50", currency="USD"
        ),
        "S-1": ProductVariant.objects.create(
            product=product, sku="S-1", label="Small", price="10.00", currency="USD"
        ),
    }


def _checkout(client: Client, lines, **extra):
    # The demo site defaults to card-to-card; these tests cover signed
    # callbacks of the bundled mock, so they name that provider.
    payload = {
        "provider": "iran_gateway",
        "success_url": "http://example.com/success",
        "failure_url": "http://example.com/failure",
        "status_url": "http://example.com/status",
        "lines": lines,
        **extra,
    }
    return client.post(
        "/checkout/session", data=json.dumps(payload), content_type="application/json"
    )


def _new_order(client: Client, **extra) -> str:
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 1}], **extra)
    assert response.status_code == 200, response.content
    return response.json()["order_id"]


def _signed_post(client: Client, order_id: str, status: str, reference: str, **extra):
    body = {
        "order_id": order_id,
        "status": status,
        "reference": reference,
        "signature": _sign(order_id, status, reference),
        **extra,
    }
    return client.post(
        "/payments/callback", data=json.dumps(body), content_type="application/json"
    )


def _signed_get(client: Client, order_id: str, status: str, reference: str):
    return client.get(
        "/payments/callback",
        {
            "order_id": order_id,
            "status": status,
            "reference": reference,
            "signature": _sign(order_id, status, reference),
        },
    )


def _status(order_id: str) -> str:
    return Order.objects.get(order_id=order_id).status


def _settings_subprocess(env_overrides: dict[str, str], code: str = "import wg_runtime.settings"):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "WG_", "PYTEST_"))
    }
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=False
    )


PRODUCTION_ENV = {
    "DJANGO_DEBUG": "False",
    "DJANGO_SECRET_KEY": "k" * 50,
    "WG_PAYMENT_CALLBACK_SECRET": "s" * 40,
}


# --------------------------------------------------------------------------
# Happy path
# --------------------------------------------------------------------------


def test_checkout_and_signed_return_marks_order_paid():
    client = Client()
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 2}])
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["status"] == "pending"
    assert data["redirect_url"].startswith("http://")
    order_id = data["order_id"]

    callback = _signed_get(client, order_id, "paid", "TEST-REF")
    assert callback.status_code == 302
    assert callback.url.startswith("http://example.com/success?")

    status_payload = client.get(f"/orders/{order_id}").json()
    assert status_payload["status"] == "paid"
    assert status_payload["subtotal_amount"] == "25.00"
    assert status_payload["tax_amount"] == "2.25"  # simple_vat 9% from config.yaml
    assert status_payload["shipping_amount"] == "0.00"
    assert status_payload["total_amount"] == "27.25"
    assert status_payload["lines"][0]["price"] == "12.50"

    outbox_types = set(IntegrationOutboxEvent.objects.values_list("event_type", flat=True))
    assert {"order_created", "payment_succeeded", "order_paid"} <= outbox_types


def test_checkout_allows_cross_origin_post_without_csrf():
    client = Client(enforce_csrf_checks=True)
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 2}])
    assert response.status_code == 200
    assert response.json()["order_id"]


def test_signed_webhook_is_idempotent_for_duplicate_event_key():
    client = Client()
    order_id = _new_order(client)
    first = _signed_post(client, order_id, "paid", "TEST-IDEMP", idempotency_key="evt-001")
    second = _signed_post(client, order_id, "paid", "TEST-IDEMP", idempotency_key="evt-001")
    assert first.status_code == 200
    assert second.status_code == 200
    assert PaymentAttempt.objects.filter(event_idempotency_key="evt-001").count() == 1
    assert _status(order_id) == "paid"


def test_repeated_paid_webhook_with_new_key_does_not_duplicate_attempts():
    client = Client()
    order_id = _new_order(client)
    for key in ("evt-a", "evt-b"):
        assert _signed_post(client, order_id, "paid", "R", idempotency_key=key).status_code == 200
    assert PaymentAttempt.objects.filter(order__order_id=order_id, status="paid").count() == 1


def test_catalog_snapshot_returns_only_published_products():
    product = Product.objects.create(
        name="Snapshot Product", slug="snapshot-product", metadata={"source": "runtime"}
    )
    ProductVariant.objects.create(
        product=product, sku="SNAP-001", label="Snapshot Variant", price="29.99", currency="USD"
    )
    hidden = Product.objects.create(name="Hidden", slug="hidden-product", is_published=False)
    ProductVariant.objects.create(
        product=hidden, sku="HIDDEN-001", label="Hidden", price="9.99", currency="USD"
    )

    payload = Client().get("/catalog/snapshot").json()
    by_slug = {item["slug"]: item for item in payload["products"]}
    assert "hidden-product" not in by_slug
    assert by_slug["snapshot-product"]["variants"][0]["sku"] == "SNAP-001"


def test_cors_preflight_echoes_allowed_origin_only(settings):
    settings.DEBUG = False
    settings.WG_CORS_ALLOWED_ORIGINS = ["http://localhost:8000"]
    client = Client()
    ok = client.options(
        "/checkout/session",
        HTTP_ORIGIN="http://localhost:8000",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="Content-Type",
    )
    assert ok.status_code == 200
    assert ok["Access-Control-Allow-Origin"] == "http://localhost:8000"
    assert "Content-Type" in ok["Access-Control-Allow-Headers"]
    assert "POST" in ok["Access-Control-Allow-Methods"]

    denied = client.options(
        "/checkout/session",
        HTTP_ORIGIN="https://evil.example.com",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
    )
    assert "Access-Control-Allow-Origin" not in denied


def test_staff_orders_requires_jwt():
    assert Client().get("/staff/orders").status_code == 401


def test_staff_orders_returns_list_for_staff_jwt(jwt_client):
    Order.objects.create(
        order_id="ORD-TEST-001", status=Order.STATUS_PAID, total_amount="10.00", currency="USD"
    )
    response = jwt_client.get("/staff/orders")
    assert response.status_code == 200
    assert any(item["order_id"] == "ORD-TEST-001" for item in response.json()["orders"])


# --------------------------------------------------------------------------
# T1 forged price
# --------------------------------------------------------------------------


def test_t1_prices_come_from_catalog_not_client():
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": 3}])
    assert response.status_code == 200, response.content
    order = Order.objects.get(order_id=response.json()["order_id"])
    assert str(order.subtotal_amount) == "37.50"
    line = order.lines.get()
    assert str(line.price) == "12.50"
    assert line.variant_id is not None


@pytest.mark.parametrize(
    "line_extra",
    [{"price": "1"}, {"price": "0.01"}, {"total_amount": "1"}, {"amount": "1"}],
)
def test_t1_client_supplied_price_on_line_is_rejected(line_extra):
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": 1, **line_extra}])
    assert response.status_code == 400
    assert Order.objects.count() == 0


@pytest.mark.parametrize("field", ["total_amount", "subtotal_amount", "price"])
def test_t1_client_supplied_total_on_order_is_rejected(field):
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": 1}], **{field: "1"})
    assert response.status_code == 400
    assert Order.objects.count() == 0


def test_t1_unknown_or_unpublished_sku_is_rejected(catalog):
    client = Client()
    assert _checkout(client, [{"sku": "NOPE", "quantity": 1}]).status_code == 400
    variant = catalog["SKU-001"]
    variant.is_published = False
    variant.save()
    assert _checkout(client, [{"sku": "SKU-001", "quantity": 1}]).status_code == 400
    assert Order.objects.count() == 0


def test_t1_unknown_line_fields_are_rejected():
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": 1, "discount": "99"}])
    assert response.status_code == 400


# --------------------------------------------------------------------------
# T2 invalid quantity
# --------------------------------------------------------------------------


@pytest.mark.parametrize("quantity", [0, -5, 1.5, "abc", True, None, 10_000])
def test_t2_invalid_quantity_is_rejected(quantity):
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": quantity}])
    assert response.status_code == 400
    assert Order.objects.count() == 0


def test_t2_duplicate_lines_cannot_bypass_quantity_limit(settings):
    settings.WG_CHECKOUT_MAX_QUANTITY = 5
    lines = [{"sku": "SKU-001", "quantity": 3}, {"sku": "SKU-001", "quantity": 3}]
    assert _checkout(Client(), lines).status_code == 400


def test_t2_too_many_lines_is_rejected(settings):
    settings.WG_CHECKOUT_MAX_LINES = 1
    lines = [{"sku": "SKU-001", "quantity": 1}, {"sku": "S-1", "quantity": 1}]
    assert _checkout(Client(), lines).status_code == 400


# --------------------------------------------------------------------------
# T3 forged payment callback
# --------------------------------------------------------------------------


def test_t3_unsigned_get_callback_never_marks_order_paid():
    client = Client()
    order_id = _new_order(client)
    response = client.get(
        "/payments/callback", {"order_id": order_id, "status": "paid", "reference": "x"}
    )
    assert response.status_code == 302
    assert _status(order_id) == "pending_payment"
    assert "status=paid" not in response.url


def test_t3_bad_signature_is_ignored_on_get_and_rejected_on_post():
    client = Client()
    order_id = _new_order(client)
    bad = {"order_id": order_id, "status": "paid", "reference": "x", "signature": "0" * 64}
    client.get("/payments/callback", bad)
    posted = client.post(
        "/payments/callback", data=json.dumps(bad), content_type="application/json"
    )
    assert posted.status_code == 400
    assert _status(order_id) == "pending_payment"


def test_t3_unsigned_post_callback_is_rejected():
    client = Client()
    order_id = _new_order(client)
    response = client.post(
        "/payments/callback",
        data=json.dumps({"order_id": order_id, "status": "paid", "reference": "x"}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert _status(order_id) == "pending_payment"


def test_t3_signature_is_bound_to_status_and_reference():
    client = Client()
    order_id = _new_order(client)
    signature_for_cancel = _sign(order_id, "cancelled", "R")
    response = client.post(
        "/payments/callback",
        data=json.dumps(
            {"order_id": order_id, "status": "paid", "reference": "R", "signature": signature_for_cancel}
        ),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert _status(order_id) == "pending_payment"


def test_t3_signature_header_is_accepted():
    client = Client()
    order_id = _new_order(client)
    response = client.post(
        "/payments/callback",
        data=json.dumps({"order_id": order_id, "status": "paid", "reference": "H"}),
        content_type="application/json",
        HTTP_X_SIGNATURE=_sign(order_id, "paid", "H"),
    )
    assert response.status_code == 200
    assert _status(order_id) == "paid"


# --------------------------------------------------------------------------
# T4 open redirect
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field, url",
    [
        ("success_url", "https://evil.example/ok"),
        ("failure_url", "https://example.com.evil.example/x"),
        ("status_url", "https://user@evil.example/"),
        ("success_url", "javascript:alert(1)"),
    ],
)
def test_t4_redirects_to_foreign_hosts_are_rejected(field, url):
    response = _checkout(Client(), [{"sku": "SKU-001", "quantity": 1}], **{field: url})
    assert response.status_code == 400
    assert field in response.json()
    assert Order.objects.count() == 0


def test_t4_allowlisted_subdomain_is_accepted():
    response = _checkout(
        Client(),
        [{"sku": "SKU-001", "quantity": 1}],
        success_url="https://store.shop.example/thanks?ref=a",
    )
    assert response.status_code == 200, response.content


def test_t4_redirect_query_is_urlencoded_and_keeps_existing_query():
    client = Client()
    order_id = _new_order(client, success_url="http://example.com/thanks?lang=fa")
    reference = "a&b=c d"
    redirect = _signed_get(client, order_id, "paid", reference)
    assert _status(order_id) == "paid"
    assert redirect.url.startswith("http://example.com/thanks?lang=fa&order_id=")
    assert "b=c" not in redirect.url


def test_t4_redirect_falls_back_when_stored_url_is_no_longer_allowed(settings):
    client = Client()
    order_id = _new_order(client)
    settings.WG_ALLOWED_REDIRECT_HOSTS = []
    redirect = client.get("/payments/callback", {"order_id": order_id})
    assert redirect.url.startswith(f"/orders/{order_id}?")


# --------------------------------------------------------------------------
# T5 invalid state transitions
# --------------------------------------------------------------------------


def test_t5_invalid_transition_returns_409_not_500():
    client = Client()
    order_id = _new_order(client)
    assert _signed_post(client, order_id, "paid", "R1").status_code == 200
    conflict = _signed_post(client, order_id, "failed", "R2")
    assert conflict.status_code == 409
    assert _status(order_id) == "paid"


def test_t5_invalid_transition_on_browser_return_redirects_to_failure():
    client = Client()
    order_id = _new_order(client)
    _signed_post(client, order_id, "paid", "R1")
    redirect = _signed_get(client, order_id, "failed", "R3")
    assert redirect.status_code == 302
    assert redirect.url.startswith("http://example.com/failure?")
    assert "error=invalid_transition" in redirect.url
    assert _status(order_id) == "paid"
    assert PaymentAttempt.objects.filter(order__order_id=order_id, status="failed").count() == 0


def test_t5_missing_status_does_not_default_to_paid():
    client = Client()
    order_id = _new_order(client)
    response = client.post(
        "/payments/callback",
        data=json.dumps({"order_id": order_id, "reference": "R", "signature": _sign(order_id, "", "R")}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert _status(order_id) == "pending_payment"


# --------------------------------------------------------------------------
# T6 gateway confirms a different amount
# --------------------------------------------------------------------------


def test_t6_amount_mismatch_from_gateway_is_not_treated_as_paid(monkeypatch):
    from wg_commerce.extension import ShaparakLikePaymentAdapter
    from wg_contracts.integrations import ok_result

    def verify_with_wrong_amount(self, payload, provider_config):
        return ok_result(
            provider=self.name,
            reference=str(payload.get("reference", "")),
            metadata={"verified": True, "amount": "1.00"},
        )

    monkeypatch.setattr(ShaparakLikePaymentAdapter, "verify_callback", verify_with_wrong_amount)
    client = Client()
    order_id = _new_order(client)
    response = _signed_post(client, order_id, "paid", "R")
    assert response.status_code == 200
    assert _status(order_id) == "failed"


# --------------------------------------------------------------------------
# T7 brute force / abuse
# --------------------------------------------------------------------------


def test_t7_login_is_rate_limited(staff_user):
    from rest_framework.settings import api_settings
    from rest_framework.throttling import ScopedRateThrottle

    original = ScopedRateThrottle.THROTTLE_RATES
    ScopedRateThrottle.THROTTLE_RATES = {**api_settings.DEFAULT_THROTTLE_RATES, "login": "3/min"}
    try:
        client = Client()
        codes = [
            client.post(
                "/token/obtain/",
                data=json.dumps({"username": "staff", "password": "wrong"}),
                content_type="application/json",
            ).status_code
            for _ in range(4)
        ]
    finally:
        ScopedRateThrottle.THROTTLE_RATES = original
    assert codes == [401, 401, 401, 429]


@pytest.mark.parametrize(
    "view_path, scope",
    [
        ("wg_runtime.runtime.views.CheckoutSessionAPIView", "checkout"),
        ("wg_runtime.runtime.views.PaymentCallbackAPIView", "payment_callback"),
        ("wg_runtime.runtime.views.PublicOrderStatusAPIView", "order_status"),
        ("wg_runtime.runtime.views.ThrottledTokenObtainPairView", "login"),
        ("wg_runtime.runtime.views.ThrottledTokenRefreshView", "login"),
    ],
)
def test_t7_public_endpoints_have_throttle_scopes(view_path, scope):
    from django.utils.module_loading import import_string
    from rest_framework.settings import api_settings

    assert import_string(view_path).throttle_scope == scope
    assert scope in api_settings.DEFAULT_THROTTLE_RATES


def test_t7_password_validators_reject_weak_passwords():
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    for weak in ["123456", "password", "short1"]:
        with pytest.raises(ValidationError):
            validate_password(weak)
    validate_password("correct-horse-battery-staple-42")


# --------------------------------------------------------------------------
# T8 insecure production configuration
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"WG_PAYMENT_CALLBACK_SECRET": ""}, "WG_PAYMENT_CALLBACK_SECRET"),
        ({"WG_PAYMENT_CALLBACK_SECRET": "short"}, "WG_PAYMENT_CALLBACK_SECRET"),
        ({"WG_REQUIRE_SIGNED_CALLBACKS": "False"}, "WG_REQUIRE_SIGNED_CALLBACKS"),
        ({"DJANGO_SECRET_KEY": ""}, "DJANGO_SECRET_KEY"),
    ],
)
def test_t8_production_refuses_to_start_when_insecure(overrides, message):
    result = _settings_subprocess({**PRODUCTION_ENV, **overrides})
    assert result.returncode != 0
    assert message in result.stderr


def test_t8_production_settings_enable_transport_security():
    code = (
        "import json, wg_runtime.settings as s;"
        "print(json.dumps({k: getattr(s, k) for k in ["
        "'SECURE_SSL_REDIRECT','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE',"
        "'SECURE_HSTS_SECONDS','AUTH_PASSWORD_VALIDATORS','WG_ALLOW_MOCK_PAYMENTS',"
        "'WG_REQUIRE_SIGNED_CALLBACKS']}));"
        "print(json.dumps(s.REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES']))"
    )
    result = _settings_subprocess(PRODUCTION_ENV, code)
    assert result.returncode == 0, result.stderr
    values_line, renderers_line = result.stdout.strip().splitlines()
    values = json.loads(values_line)
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SESSION_COOKIE_SECURE"] is True
    assert values["CSRF_COOKIE_SECURE"] is True
    assert values["SECURE_HSTS_SECONDS"] >= 31536000
    assert len(values["AUTH_PASSWORD_VALIDATORS"]) >= 4
    assert values["WG_ALLOW_MOCK_PAYMENTS"] is False
    assert values["WG_REQUIRE_SIGNED_CALLBACKS"] is True
    assert json.loads(renderers_line) == ["rest_framework.renderers.JSONRenderer"]


def test_manage_py_runs_directly_from_the_wg_runtime_folder():
    """Regression: a local celery.py shadowed the real celery package when
    manage.py was run from inside the folder (sys.path[0])."""
    import wg_runtime

    runtime_dir = os.path.dirname(wg_runtime.__file__)
    assert not os.path.exists(os.path.join(runtime_dir, "celery.py"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "WG_"))}
    env.update(DJANGO_DEBUG="True")
    result = subprocess.run(
        [sys.executable, "manage.py", "check"],
        cwd=runtime_dir, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "no issues" in result.stdout


def test_celery_app_is_importable_and_discovers_tasks():
    from wg_runtime import celery_app

    assert celery_app.main == "wg_runtime"
    celery_app.loader.import_default_modules()
    assert "wg_runtime.runtime.integrations.tasks.dispatch_outbox_event" in celery_app.tasks
