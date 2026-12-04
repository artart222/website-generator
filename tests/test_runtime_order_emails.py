"""Order e-mails to the customer and the seller (item 4.11)."""

from __future__ import annotations

import json
import smtplib

import pytest
from django.test import Client
from wg_runtime.runtime.emails import render_email
from wg_runtime.runtime.integrations import outbox
from wg_runtime.runtime.integrations.services import (
    confirm_manual_payment,
    mark_order_fulfilled,
)
from wg_runtime.runtime.models import (
    IntegrationOutboxEvent,
    Order,
    Product,
    ProductVariant,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _shop(settings):
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    settings.WG_EMAIL_SELLER = ["seller@shop.example"]
    settings.DEFAULT_FROM_EMAIL = "shop@shop.example"
    product = Product.objects.create(name="Copper Tea Tray", slug="copper-tea-tray")
    ProductVariant.objects.create(
        product=product, sku="COPPER-TRAY-34", label="34 cm", price="3290000", currency="IRR"
    )
    ProductVariant.objects.create(product=product, sku="COPPER-TRAY-40", label="40 cm", price="10000", currency="IRR")


@pytest.fixture
def emails_on(settings):
    settings.WG_EMAIL_NOTIFICATIONS = True
    settings.WG_EMAIL_SYNC = True


def _checkout(client: Client, *, email: str = "buyer@example.com", run=None) -> Order:
    body = {
        "provider": "card_to_card",
        "status_url": "https://shop.example/order-status/",
        "success_url": "https://shop.example/thanks/",
        "lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}, {"sku": "COPPER-TRAY-40", "quantity": 2}],
    }
    if email:
        body["metadata"] = {"customer_email": email}
    response = client.post("/checkout/session", data=json.dumps(body), content_type="application/json")
    assert response.status_code == 200, response.content
    return Order.objects.get(order_id=response.json()["order_id"])


def test_emails_are_off_by_default(mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        _checkout(Client())
    assert not mailoutbox
    assert not IntegrationOutboxEvent.objects.filter(provider_domain="email").exists()


def test_order_placed_paid_and_shipped_emails(emails_on, mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        order = _checkout(Client())
    assert [message.to for message in mailoutbox] == [["buyer@example.com"], ["seller@shop.example"]]
    customer, seller = mailoutbox
    assert order.order_id in customer.subject
    assert "3,310,000 IRR" in customer.body or "3,310,000" in customer.body
    assert "0000-0000-0000-0000" in customer.body  # card-to-card instructions
    assert f"https://shop.example/order-status/?order_id={order.order_id}" in customer.body
    assert "Payment received" in seller.body
    assert customer.from_email == "shop@shop.example"

    with django_capture_on_commit_callbacks(execute=True):
        confirm_manual_payment(order=order, actor="owner")
    assert len(mailoutbox) == 4
    assert "payment received" in mailoutbox[2].subject

    with django_capture_on_commit_callbacks(execute=True):
        mark_order_fulfilled(order=Order.objects.get(pk=order.pk), actor="owner")
    assert len(mailoutbox) == 6
    assert "on its way" in mailoutbox[4].subject


def test_persian_email_in_rial_with_jalali_date(emails_on, settings, mailoutbox, django_capture_on_commit_callbacks):
    settings.WG_EMAIL_LANGUAGE = "fa"
    with django_capture_on_commit_callbacks(execute=True):
        order = _checkout(Client())
    customer = mailoutbox[0]
    assert "ثبت شد" in customer.subject
    assert "۳٬۳۱۰٬۰۰۰ ریال" in customer.body
    assert "کارت‌به‌کارت" in customer.body
    assert "۱۴" in customer.body  # Jalali year 14xx in Persian digits
    assert "تومان" not in customer.body
    settings.WG_EMAIL_LANGUAGE = "en"
    subject, _ = render_email(order, "order_placed", "customer")
    assert subject.endswith(f"we received your order {order.order_id}")


def test_emails_are_sent_once(emails_on, mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        order = _checkout(Client())
    event = IntegrationOutboxEvent.objects.get(provider_domain="email", event_type="email.order_placed")
    outbox.process_outbox_event(event.id)
    from wg_runtime.runtime.emails import queue_order_email

    with django_capture_on_commit_callbacks(execute=True):
        queue_order_email(order, "order_placed")
    assert len(mailoutbox) == 2
    assert IntegrationOutboxEvent.objects.filter(provider_domain="email").count() == 1


def test_no_customer_address_only_mails_the_seller(emails_on, mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        _checkout(Client(), email="")
    assert [message.to for message in mailoutbox] == [["seller@shop.example"]]


def test_invalid_customer_email_is_rejected(emails_on):
    response = Client().post(
        "/checkout/session",
        data=json.dumps(
            {
                "provider": "card_to_card",
                "lines": [{"sku": "COPPER-TRAY-34", "quantity": 1}],
                "metadata": {"customer_email": "not an address"},
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert "metadata" in response.json()


def test_smtp_failure_is_retried(emails_on, monkeypatch, django_capture_on_commit_callbacks):
    def broken(*_args, **_kwargs):
        raise smtplib.SMTPServerDisconnected("down")

    monkeypatch.setattr("django.core.mail.backends.locmem.EmailBackend.send_messages", broken)
    with django_capture_on_commit_callbacks(execute=True):
        order = _checkout(Client())  # checkout itself still succeeds
    assert order.status == Order.STATUS_PENDING_PAYMENT
    event = IntegrationOutboxEvent.objects.get(provider_domain="email")
    assert event.status == IntegrationOutboxEvent.STATUS_FAILED
    assert event.attempts == 1
    assert event.next_attempt_at is not None


def test_celery_unreachable_falls_back_to_sending_now(settings, monkeypatch, mailoutbox, django_capture_on_commit_callbacks):
    settings.WG_EMAIL_NOTIFICATIONS = True
    settings.WG_EMAIL_SYNC = False
    from wg_runtime.runtime.integrations import tasks

    calls = []

    def unreachable(event_id):
        calls.append(event_id)
        raise ConnectionError("no broker")

    monkeypatch.setattr(tasks.dispatch_outbox_event, "delay", unreachable)
    with django_capture_on_commit_callbacks(execute=True):
        _checkout(Client())
    assert calls  # Celery was tried first
    assert len(mailoutbox) == 2


def test_smtp_settings_come_from_the_environment(tmp_path):
    from django.conf import DEPRECATED_EMAIL_SETTINGS
    from wg_runtime import settings as runtime_settings
    from wg_runtime.settings import build_mailers

    assert runtime_settings.WG_EMAIL_NOTIFICATIONS is False
    for name in DEPRECATED_EMAIL_SETTINGS:
        assert not hasattr(runtime_settings, name)
    default = runtime_settings.MAILERS["default"]
    assert default["BACKEND"] == "django.core.mail.backends.smtp.EmailBackend"
    options = default["OPTIONS"]
    assert options == {
        "host": "localhost",
        "port": 587,
        "username": "",
        "password": "",
        "use_ssl": False,
        "use_tls": True,
        "timeout": 15,
    }

    secret = tmp_path / "smtp_password"
    secret.write_text("from-file\n", encoding="utf-8")
    mailers = build_mailers(
        {
            "WG_EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend",
            "WG_SMTP_HOST": "smtp.example.com",
            "WG_SMTP_PORT": "465",
            "WG_SMTP_USER": "shop@example.com",
            "WG_SMTP_PASSWORD_FILE": str(secret),
            "WG_SMTP_SSL": "True",
            "WG_SMTP_STARTTLS": "True",  # SSL wins, as before
            "WG_SMTP_TIMEOUT": "30",
        }
    )
    options = mailers["default"]["OPTIONS"]
    assert mailers["default"]["BACKEND"] == "django.core.mail.backends.console.EmailBackend"
    assert options["host"] == "smtp.example.com"
    assert options["port"] == 465
    assert options["username"] == "shop@example.com"
    assert options["password"] == "from-file"
    assert options["use_ssl"] is True
    assert options["use_tls"] is False
    assert options["timeout"] == 30
    assert build_mailers({"WG_SMTP_PASSWORD": "direct", "WG_SMTP_PASSWORD_FILE": str(secret)})[
        "default"
    ]["OPTIONS"]["password"] == "direct"
