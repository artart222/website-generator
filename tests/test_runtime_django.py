import hashlib
import hmac
import json

import pytest
from django.test import Client

from wg_runtime.runtime.models import IntegrationOutboxEvent, Product, ProductVariant

# Every test in this module gets a clean, isolated database (rolled back after).
pytestmark = pytest.mark.django_db


CALLBACK_SECRET = "test-callback-secret-0123456789abcdef"


def _sign(order_id: str, status: str, reference: str) -> str:
    message = f"{order_id}:{status}:{reference}".encode("utf-8")
    return hmac.new(CALLBACK_SECRET.encode("utf-8"), message, hashlib.sha256).hexdigest()


@pytest.fixture(autouse=True)
def _signed_callbacks(settings):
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


def test_django_runtime_checkout_flow():
    client = Client()
    payload = {
        "provider": "local_gateway",
        "success_url": "http://example.com/success",
        "failure_url": "http://example.com/failure",
        "status_url": "http://example.com/status",
        "lines": [
            {"sku": "SKU-001", "quantity": 2}
        ],
    }

    response = client.post(
        "/checkout/session",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "pending"
    assert data["redirect_url"].startswith("http://")
    assert data["order_id"]

    order_id = data["order_id"]
    callback = client.get(
        "/payments/callback",
        {
            "order_id": order_id,
            "status": "paid",
            "reference": "TEST-REF",
            "signature": _sign(order_id, "paid", "TEST-REF"),
        },
    )
    assert callback.status_code == 302
    assert "success" in callback.url

    status_response = client.get(f"/orders/{order_id}")
    assert status_response.status_code == 200
    status_payload = status_response.json()
    assert status_payload["order_id"] == order_id
    assert status_payload["status"] == "paid"
    assert status_payload["subtotal_amount"] == "25.00"
    assert status_payload["tax_amount"] == "2.25"
    assert status_payload["shipping_amount"] == "0.00"
    assert status_payload["total_amount"] == "27.25"

    outbox_types = set(IntegrationOutboxEvent.objects.values_list("event_type", flat=True))
    assert "order_created" in outbox_types
    assert "payment_succeeded" in outbox_types
    assert "order_paid" in outbox_types


def test_django_runtime_cors_preflight_echoes_allowed_origin_only():
    """CORS is scoped to an allow-list (no blanket ``*`` in production)."""
    from django.test import override_settings

    client = Client()
    allowed = "http://localhost:8000"
    with override_settings(DEBUG=False, WG_CORS_ALLOWED_ORIGINS=[allowed]):
        ok = client.options(
            "/checkout/session",
            HTTP_ORIGIN=allowed,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="Content-Type",
        )
        assert ok.status_code == 200
        assert ok["Access-Control-Allow-Origin"] == allowed
        assert "Content-Type" in ok["Access-Control-Allow-Headers"]
        assert "POST" in ok["Access-Control-Allow-Methods"]

        # A disallowed origin receives no CORS grant.
        denied = client.options(
            "/checkout/session",
            HTTP_ORIGIN="https://evil.example.com",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        assert "Access-Control-Allow-Origin" not in denied


def test_django_runtime_allows_cross_origin_post_without_csrf():
    client = Client(enforce_csrf_checks=True)
    payload = {
        "provider": "local_gateway",
        "success_url": "http://example.com/success",
        "failure_url": "http://example.com/failure",
        "status_url": "http://example.com/status",
        "lines": [
            {"sku": "SKU-001", "quantity": 2}
        ],
    }

    response = client.post(
        "/checkout/session",
        data=json.dumps(payload),
        content_type="application/json",
    )

    assert response.status_code == 200
    data = response.json()
    assert data["order_id"]


def test_django_runtime_catalog_snapshot_endpoint_returns_published_products():
    from wg_runtime.runtime.models import Product, ProductVariant

    product = Product.objects.create(
        name="Snapshot Product",
        slug="snapshot-product",
        description="Snapshot product description",
        is_published=True,
        metadata={"source": "runtime"},
    )
    ProductVariant.objects.create(
        product=product,
        sku="SNAP-001",
        label="Snapshot Variant",
        price="29.99",
        currency="USD",
        is_published=True,
        metadata={"inventory": "in_stock"},
    )

    unpublished = Product.objects.create(
        name="Hidden Product",
        slug="hidden-product",
        description="Should not be visible",
        is_published=False,
    )
    ProductVariant.objects.create(
        product=unpublished,
        sku="HIDDEN-001",
        label="Hidden Variant",
        price="9.99",
        currency="USD",
        is_published=True,
    )

    client = Client()
    response = client.get("/catalog/snapshot")
    assert response.status_code == 200
    payload = response.json()
    assert "products" in payload
    by_slug = {item["slug"]: item for item in payload["products"]}
    assert "hidden-product" not in by_slug
    assert by_slug["snapshot-product"]["variants"][0]["sku"] == "SNAP-001"


def test_django_runtime_callback_is_idempotent_for_duplicate_event_key():
    client = Client()
    payload = {
        "provider": "local_gateway",
        "success_url": "http://example.com/success",
        "failure_url": "http://example.com/failure",
        "status_url": "http://example.com/status",
        "lines": [
            {"sku": "SKU-001", "quantity": 1}
        ],
    }
    response = client.post(
        "/checkout/session",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert response.status_code == 200
    order_id = response.json()["order_id"]

    callback_payload = {
        "order_id": order_id,
        "status": "paid",
        "reference": "TEST-IDEMP",
        "idempotency_key": "evt-001",
        "signature": _sign(order_id, "paid", "TEST-IDEMP"),
    }
    first = client.post("/payments/callback", data=json.dumps(callback_payload), content_type="application/json")
    second = client.post("/payments/callback", data=json.dumps(callback_payload), content_type="application/json")
    assert first.status_code == 200
    assert second.status_code == 200

    from wg_runtime.runtime.models import Order, PaymentAttempt

    order = Order.objects.get(order_id=order_id)
    attempts = PaymentAttempt.objects.filter(order=order, event_idempotency_key="evt-001")
    assert attempts.count() == 1
    assert order.status == "paid"


def test_payment_callback_rejects_forged_request_when_signing_required():
    """With signed callbacks required, an unsigned callback cannot mark paid."""
    import hashlib
    import hmac

    from django.test import override_settings

    client = Client()
    checkout = client.post(
        "/checkout/session",
        data=json.dumps(
            {
                "success_url": "http://example.com/success",
                "failure_url": "http://example.com/failure",
                "status_url": "http://example.com/status",
                "lines": [
                    {"sku": "S-1", "quantity": 1}
                ],
            }
        ),
        content_type="application/json",
    )
    order_id = checkout.json()["order_id"]

    secret = "top-secret"
    with override_settings(
        WG_REQUIRE_SIGNED_CALLBACKS=True, WG_PAYMENT_CALLBACK_SECRET=secret
    ):
        # Forged (unsigned) callback is rejected and the order is NOT paid.
        forged = client.post(
            "/payments/callback",
            data=json.dumps({"order_id": order_id, "status": "paid", "reference": "X"}),
            content_type="application/json",
        )
        assert forged.status_code == 400

        from wg_runtime.runtime.models import Order

        assert Order.objects.get(order_id=order_id).status != "paid"

        # Correctly signed callback succeeds.
        message = f"{order_id}:paid:X".encode("utf-8")
        signature = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
        signed = client.post(
            "/payments/callback",
            data=json.dumps(
                {"order_id": order_id, "status": "paid", "reference": "X", "signature": signature}
            ),
            content_type="application/json",
        )
        assert signed.status_code == 200
        assert Order.objects.get(order_id=order_id).status == "paid"


def test_staff_orders_requires_jwt():
    client = Client()
    response = client.get("/staff/orders")
    assert response.status_code == 401


def test_staff_orders_returns_list_for_staff_jwt(jwt_client):
    from wg_runtime.runtime.models import Order

    Order.objects.create(
        order_id="ORD-TEST-001",
        status=Order.STATUS_PAID,
        total_amount="10.00",
        currency="USD",
    )
    response = jwt_client.get("/staff/orders")
    assert response.status_code == 200
    payload = response.json()
    assert "orders" in payload
    assert any(item["order_id"] == "ORD-TEST-001" for item in payload["orders"])


def _checkout(client, lines, **extra):
    payload = {
        "success_url": "http://example.com/success",
        "failure_url": "http://example.com/failure",
        "lines": lines,
        **extra,
    }
    return client.post(
        "/checkout/session", data=json.dumps(payload), content_type="application/json"
    )


def test_checkout_prices_come_from_catalog_not_client():
    from wg_runtime.runtime.models import Order

    client = Client()
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 3}])
    assert response.status_code == 200, response.content
    order = Order.objects.get(order_id=response.json()["order_id"])
    assert str(order.subtotal_amount) == "37.50"
    line = order.lines.get()
    assert str(line.price) == "12.50"
    assert line.variant_id is not None


@pytest.mark.parametrize("field", ["price", "total_amount", "amount"])
def test_checkout_rejects_client_supplied_price(field):
    from wg_runtime.runtime.models import Order

    client = Client()
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 1, field: "1"}])
    assert response.status_code == 400
    assert Order.objects.count() == 0


@pytest.mark.parametrize("quantity", [0, -5, 1.5, "abc", True, 10_000])
def test_checkout_rejects_invalid_quantity(quantity):
    from wg_runtime.runtime.models import Order

    client = Client()
    response = _checkout(client, [{"sku": "SKU-001", "quantity": quantity}])
    assert response.status_code == 400
    assert Order.objects.count() == 0


def test_checkout_rejects_unknown_or_unpublished_sku(catalog):
    client = Client()
    assert _checkout(client, [{"sku": "NOPE", "quantity": 1}]).status_code == 400
    variant = catalog["SKU-001"]
    variant.is_published = False
    variant.save()
    assert _checkout(client, [{"sku": "SKU-001", "quantity": 1}]).status_code == 400


def _new_order(client) -> str:
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 1}])
    assert response.status_code == 200, response.content
    return response.json()["order_id"]


def test_unsigned_get_callback_never_marks_order_paid():
    from wg_runtime.runtime.models import Order

    client = Client()
    order_id = _new_order(client)
    response = client.get(
        "/payments/callback", {"order_id": order_id, "status": "paid", "reference": "x"}
    )
    assert response.status_code == 302
    assert Order.objects.get(order_id=order_id).status == "pending_payment"
    assert "status=paid" not in response.url


def test_get_callback_with_bad_signature_is_ignored():
    from wg_runtime.runtime.models import Order

    client = Client()
    order_id = _new_order(client)
    client.get(
        "/payments/callback",
        {"order_id": order_id, "status": "paid", "reference": "x", "signature": "0" * 64},
    )
    assert Order.objects.get(order_id=order_id).status == "pending_payment"


def test_unsigned_post_callback_is_rejected():
    from wg_runtime.runtime.models import Order

    client = Client()
    order_id = _new_order(client)
    response = client.post(
        "/payments/callback",
        data=json.dumps({"order_id": order_id, "status": "paid", "reference": "x"}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert Order.objects.get(order_id=order_id).status == "pending_payment"


def test_invalid_transition_returns_409_not_500():
    from wg_runtime.runtime.models import Order

    client = Client()
    order_id = _new_order(client)

    def post(status, reference):
        return client.post(
            "/payments/callback",
            data=json.dumps(
                {
                    "order_id": order_id,
                    "status": status,
                    "reference": reference,
                    "signature": _sign(order_id, status, reference),
                }
            ),
            content_type="application/json",
        )

    assert post("paid", "R1").status_code == 200
    conflict = post("failed", "R2")
    assert conflict.status_code == 409
    assert Order.objects.get(order_id=order_id).status == "paid"

    # The browser return path redirects to the failure page instead of a 500.
    redirect = client.get(
        "/payments/callback",
        {
            "order_id": order_id,
            "status": "failed",
            "reference": "R3",
            "signature": _sign(order_id, "failed", "R3"),
        },
    )
    assert redirect.status_code == 302
    assert "error=invalid_transition" in redirect.url
    assert Order.objects.get(order_id=order_id).status == "paid"


def test_repeated_paid_callback_with_new_key_does_not_duplicate_attempts():
    from wg_runtime.runtime.models import PaymentAttempt

    client = Client()
    order_id = _new_order(client)
    for key in ("evt-a", "evt-b"):
        response = client.post(
            "/payments/callback",
            data=json.dumps(
                {
                    "order_id": order_id,
                    "status": "paid",
                    "reference": "R",
                    "idempotency_key": key,
                    "signature": _sign(order_id, "paid", "R"),
                }
            ),
            content_type="application/json",
        )
        assert response.status_code == 200
    assert PaymentAttempt.objects.filter(order__order_id=order_id, status="paid").count() == 1


def _import_settings_with_env(env_overrides: dict[str, str]):
    import os
    import subprocess
    import sys

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "WG_", "PYTEST_"))
    }
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, "-c", "import wg_runtime.settings"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({}, "WG_PAYMENT_CALLBACK_SECRET"),
        ({"WG_PAYMENT_CALLBACK_SECRET": "short"}, "WG_PAYMENT_CALLBACK_SECRET"),
        (
            {"WG_PAYMENT_CALLBACK_SECRET": "x" * 40, "WG_REQUIRE_SIGNED_CALLBACKS": "False"},
            "WG_REQUIRE_SIGNED_CALLBACKS",
        ),
    ],
)
def test_production_settings_refuse_to_start_without_callback_secret(overrides, message):
    result = _import_settings_with_env(
        {"DJANGO_DEBUG": "False", "DJANGO_SECRET_KEY": "k" * 50, **overrides}
    )
    assert result.returncode != 0
    assert message in result.stderr


def test_production_settings_start_with_secret():
    result = _import_settings_with_env(
        {
            "DJANGO_DEBUG": "False",
            "DJANGO_SECRET_KEY": "k" * 50,
            "WG_PAYMENT_CALLBACK_SECRET": "s" * 40,
        }
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "field, url",
    [
        ("success_url", "https://evil.example/ok"),
        ("failure_url", "https://example.com.evil.example/x"),
        ("status_url", "https://user@evil.example/"),
        ("success_url", "javascript:alert(1)"),
    ],
)
def test_checkout_rejects_redirects_to_foreign_hosts(field, url):
    from wg_runtime.runtime.models import Order

    client = Client()
    response = _checkout(client, [{"sku": "SKU-001", "quantity": 1}], **{field: url})
    assert response.status_code == 400
    assert field in response.json()
    assert Order.objects.count() == 0


def test_checkout_accepts_allowlisted_subdomain():
    client = Client()
    response = _checkout(
        client,
        [{"sku": "SKU-001", "quantity": 1}],
        success_url="https://store.shop.example/thanks?ref=a",
    )
    assert response.status_code == 200, response.content


def test_callback_redirect_is_urlencoded_and_keeps_existing_query():
    from wg_runtime.runtime.models import Order

    client = Client()
    response = _checkout(
        client,
        [{"sku": "SKU-001", "quantity": 1}],
        success_url="http://example.com/thanks?lang=fa",
    )
    order_id = response.json()["order_id"]
    reference = "a&b=c d"
    redirect = client.get(
        "/payments/callback",
        {
            "order_id": order_id,
            "status": "paid",
            "reference": reference,
            "signature": _sign(order_id, "paid", reference),
        },
    )
    assert Order.objects.get(order_id=order_id).status == "paid"
    assert redirect.url.startswith("http://example.com/thanks?lang=fa&order_id=")
    assert "b=c" not in redirect.url


def test_callback_redirect_falls_back_when_stored_url_is_no_longer_allowed(settings):
    from wg_runtime.runtime.models import Order

    client = Client()
    order_id = _new_order(client)
    settings.WG_ALLOWED_REDIRECT_HOSTS = []
    redirect = client.get("/payments/callback", {"order_id": order_id})
    assert redirect.url.startswith(f"/orders/{order_id}?")
    assert Order.objects.get(order_id=order_id).status == "pending_payment"


def test_login_is_rate_limited(settings, staff_user):
    from rest_framework.settings import api_settings
    from rest_framework.throttling import ScopedRateThrottle

    rates = {**api_settings.DEFAULT_THROTTLE_RATES, "login": "3/min"}
    original = ScopedRateThrottle.THROTTLE_RATES
    ScopedRateThrottle.THROTTLE_RATES = rates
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
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


@pytest.mark.parametrize(
    "view_path, scope",
    [
        ("wg_runtime.runtime.views.CheckoutSessionAPIView", "checkout"),
        ("wg_runtime.runtime.views.PaymentCallbackAPIView", "payment_callback"),
        ("wg_runtime.runtime.views.PublicOrderStatusAPIView", "order_status"),
        ("wg_runtime.runtime.views.ThrottledTokenObtainPairView", "login"),
    ],
)
def test_public_endpoints_have_throttle_scopes(view_path, scope):
    from django.utils.module_loading import import_string
    from rest_framework.settings import api_settings

    view = import_string(view_path)
    assert view.throttle_scope == scope
    assert scope in api_settings.DEFAULT_THROTTLE_RATES


def test_password_validators_reject_weak_passwords():
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError

    for weak in ["123456", "password", "short1"]:
        with pytest.raises(ValidationError):
            validate_password(weak)
    validate_password("correct-horse-battery-staple-42")


def test_production_settings_enable_transport_security():
    import os
    import subprocess
    import sys

    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "WG_", "PYTEST_"))
    }
    env.update(
        {
            "DJANGO_DEBUG": "False",
            "DJANGO_SECRET_KEY": "k" * 50,
            "WG_PAYMENT_CALLBACK_SECRET": "s" * 40,
        }
    )
    code = (
        "import json, wg_runtime.settings as s;"
        "print(json.dumps({k: getattr(s, k) for k in ["
        "'SECURE_SSL_REDIRECT','SESSION_COOKIE_SECURE','CSRF_COOKIE_SECURE',"
        "'SECURE_HSTS_SECONDS','AUTH_PASSWORD_VALIDATORS']}));"
        "print(json.dumps(s.REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES']))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True
    )
    values_line, renderers_line = result.stdout.strip().splitlines()
    values = json.loads(values_line)
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SESSION_COOKIE_SECURE"] is True
    assert values["CSRF_COOKIE_SECURE"] is True
    assert values["SECURE_HSTS_SECONDS"] >= 31536000
    assert len(values["AUTH_PASSWORD_VALIDATORS"]) >= 4
    assert json.loads(renderers_line) == ["rest_framework.renderers.JSONRenderer"]
