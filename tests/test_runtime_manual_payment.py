"""Manual (card-to-card) payments: only the seller can confirm (item 0.9)."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from django.contrib.auth.models import User  # pylint: disable=imported-auth-user
from django.test import Client
from wg_runtime.runtime.models import Order, PaymentAttempt, Product, ProductVariant

pytestmark = pytest.mark.django_db

SECRET = "manual-payment-test-secret-0123456789"


@pytest.fixture(autouse=True)
def _runtime_settings(settings):
    settings.WG_REQUIRE_SIGNED_CALLBACKS = True
    settings.WG_PAYMENT_CALLBACK_SECRET = SECRET
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    product = Product.objects.create(name="Copper Tea Tray", slug="copper-tea-tray")
    ProductVariant.objects.create(
        product=product, sku="COPPER-TRAY-34", label="34 cm", price="3290000", currency="IRR"
    )


def _manual_checkout(client: Client) -> dict:
    response = client.post(
        "/checkout/session",
        data=json.dumps(
            {
                "provider": "card_to_card",
                "status_url": "https://shop.example/order-status/",
                "success_url": "https://shop.example/thanks/",
                "lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}],
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    return response.json()


def _sign(order_id: str, status: str, reference: str) -> str:
    message = f"{order_id}:{status}:{reference}".encode()
    return hmac.new(SECRET.encode("utf-8"), message, hashlib.sha256).hexdigest()


def test_manual_checkout_waits_for_seller_and_shows_instructions():
    client = Client()
    data = _manual_checkout(client)
    assert data["status"] == "pending"
    assert data["redirect_url"].startswith("https://shop.example/order-status/?order_id=")

    order = Order.objects.get(order_id=data["order_id"])
    assert order.status == Order.STATUS_PENDING_PAYMENT
    assert order.provider == "card_to_card"

    public = client.get(f"/orders/{order.order_id}").json()
    assert public["status"] == "pending_payment"
    instructions = public["metadata"]["payment_instructions"]
    assert instructions["card_number"] == "0000-0000-0000-0000"
    assert "instructions" in instructions


@pytest.mark.parametrize("method", ["get", "post"])
def test_even_a_signed_callback_cannot_mark_manual_order_paid(method):
    client = Client()
    order_id = _manual_checkout(client)["order_id"]
    params = {
        "order_id": order_id,
        "status": "paid",
        "reference": "R",
        "signature": _sign(order_id, "paid", "R"),
    }
    if method == "get":
        response = client.get("/payments/callback", params)
        assert response.status_code == 302
    else:
        response = client.post(
            "/payments/callback", data=json.dumps(params), content_type="application/json"
        )
        assert response.status_code == 400
    assert Order.objects.get(order_id=order_id).status == Order.STATUS_PENDING_PAYMENT


def test_staff_confirms_manual_payment_via_api(jwt_client):
    order_id = _manual_checkout(Client())["order_id"]
    response = jwt_client.post(
        f"/staff/orders/{order_id}/confirm-payment",
        data=json.dumps({"reference": "receipt-123", "note": "seen in bank app"}),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    order = Order.objects.get(order_id=order_id)
    assert order.status == Order.STATUS_PAID
    attempt = PaymentAttempt.objects.get(order=order, status="paid")
    assert attempt.metadata["confirmed_by"] == "staff:staff"
    assert attempt.reference == "receipt-123"

    again = jwt_client.post(f"/staff/orders/{order_id}/confirm-payment")
    assert again.status_code == 409


def test_confirm_payment_requires_staff():
    order_id = _manual_checkout(Client())["order_id"]
    assert Client().post(f"/staff/orders/{order_id}/confirm-payment").status_code == 401
    assert Order.objects.get(order_id=order_id).status == Order.STATUS_PENDING_PAYMENT


def test_confirm_payment_refused_for_gateway_orders(jwt_client):
    response = Client().post(
        "/checkout/session",
        data=json.dumps({"provider": "iran_gateway", "lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}]}),
        content_type="application/json",
    )
    order_id = response.json()["order_id"]
    result = jwt_client.post(f"/staff/orders/{order_id}/confirm-payment")
    assert result.status_code == 400
    assert Order.objects.get(order_id=order_id).status == Order.STATUS_PENDING_PAYMENT


def test_staff_can_cancel_unpaid_but_not_paid_orders(jwt_client):
    unpaid = _manual_checkout(Client())["order_id"]
    assert jwt_client.post(f"/staff/orders/{unpaid}/cancel").status_code == 200
    assert Order.objects.get(order_id=unpaid).status == Order.STATUS_CANCELLED

    paid = _manual_checkout(Client())["order_id"]
    jwt_client.post(f"/staff/orders/{paid}/confirm-payment")
    assert jwt_client.post(f"/staff/orders/{paid}/cancel").status_code == 409
    assert Order.objects.get(order_id=paid).status == Order.STATUS_PAID


def test_unpaid_orders_are_never_cancelled_automatically():
    """The only periodic job is the outbox retry; it must not touch orders."""
    from django.conf import settings
    from wg_runtime.runtime.integrations.tasks import retry_due_outbox_events

    order_id = _manual_checkout(Client())["order_id"]
    tasks = {entry["task"] for entry in settings.CELERY_BEAT_SCHEDULE.values()}
    assert tasks == {"wg_runtime.runtime.integrations.tasks.retry_due_outbox_events"}
    retry_due_outbox_events(100)
    assert Order.objects.get(order_id=order_id).status == Order.STATUS_PENDING_PAYMENT


def test_admin_action_confirms_manual_payment(client):
    admin_user = User.objects.create_superuser("owner", "owner@example.com", "x" * 12)
    client.force_login(admin_user)
    order_id = _manual_checkout(Client())["order_id"]
    order = Order.objects.get(order_id=order_id)
    response = client.post(
        "/admin/runtime/order/",
        {"action": "confirm_manual_payments", "_selected_action": [order.pk]},
        follow=True,
    )
    assert response.status_code == 200
    order.refresh_from_db()
    assert order.status == Order.STATUS_PAID


def test_mock_gateway_is_refused_when_mock_payments_disabled(settings):
    settings.WG_ALLOW_MOCK_PAYMENTS = False
    response = Client().post(
        "/checkout/session",
        data=json.dumps({"provider": "iran_gateway", "lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}]}),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert "mock" in response.json()["detail"]
    assert Order.objects.count() == 0


def test_public_order_status_shows_payment_details_but_not_customer_details(jwt_client):
    client = Client()
    response = client.post(
        "/checkout/session",
        data=json.dumps(
            {
                "provider": "card_to_card",
                "status_url": "https://shop.example/order-status/",
                "lines": [{"sku": "COPPER-TRAY-34", "quantity": 2}],
                "metadata": {"customer_email": "sara@example.com", "customer_phone": "0912"},
            }
        ),
        content_type="application/json",
    )
    order_id = response.json()["order_id"]
    public = client.get(f"/orders/{order_id}").json()
    assert public["awaiting_seller_confirmation"] is True
    assert public["total_amount"] == "7172200.00"  # 2 trays + 9% VAT and public["created_at"]
    assert set(public["metadata"]) == {"payment_method", "payment_instructions"}
    assert "sara@example.com" not in json.dumps(public)
    jwt_client.post(f"/staff/orders/{order_id}/confirm-payment")
    public = client.get(f"/orders/{order_id}").json()
    assert public["status"] == "paid" and public["awaiting_seller_confirmation"] is False


class AcmeGateway:
    """A gateway from another package: implements PaymentProviderAdapter only."""

    name = "acme.gateway"
    verifies_with_provider = True

    def create_checkout_session(self, payload, provider_config):
        from wg_contracts.integrations import ok_result

        url = f"{provider_config['gateway_url']}/pay?order={payload['order_id']}&amount={payload['amount']}"
        return ok_result(provider=self.name, result_id=payload["order_id"], metadata={"redirect_url": url})

    def verify_callback(self, payload, provider_config):
        from wg_contracts.integrations import ok_result

        return ok_result(provider=self.name, result_id=payload["order_id"], metadata={"verified": True})

    def get_public_order_status(self, order_id, provider_config):
        from wg_contracts.integrations import ok_result

        return ok_result(provider=self.name, result_id=order_id)

    def supports_currency(self, code):
        return code == "IRR"


class AcmeAdapters:
    def register_runtime_adapters(self, registry):
        registry.register(AcmeGateway.name, AcmeGateway, metadata={"kind": "payment_provider"})


def acme_adapters():
    return AcmeAdapters()


def test_a_new_gateway_is_a_new_adapter_class_without_core_changes(settings):
    from wg_contracts.integrations import PaymentProviderAdapter
    from wg_runtime.runtime.integrations import reset_runtime_integration_context_cache

    gateway: PaymentProviderAdapter = AcmeGateway()  # type-checks against the contract
    assert gateway.supports_currency("IRR")
    settings.WG_RUNTIME_ADAPTER_PROVIDERS = [
        "wg_commerce.extension:get_extension",
        "test_runtime_manual_payment:acme_adapters",
    ]
    settings.WG_INTEGRATIONS = {
        "payments": {
            "default": "acme",
            "providers": {"acme": {"adapter": "acme.gateway", "gateway_url": "https://pay.acme.test"}},
        }
    }
    reset_runtime_integration_context_cache()
    try:
        response = Client().post(
            "/checkout/session",
            data=json.dumps({"lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}]}),
            content_type="application/json",
        )
        assert response.status_code == 200, response.content
        assert response.json()["redirect_url"].startswith("https://pay.acme.test/pay?order=")
        assert Order.objects.get(order_id=response.json()["order_id"]).provider == "acme"
    finally:
        reset_runtime_integration_context_cache()
