"""Coupons (Phase 5): checked and priced on the server, recorded on the order."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.test import Client
from django.utils import timezone
from wg_contracts.l10n import gregorian_to_jalali, jalali_to_gregorian
from wg_runtime.runtime.coupons import (
    CouponError,
    check_coupon,
    discount_for,
    normalize_code,
    redeem_coupon,
)
from wg_runtime.runtime.integrations.services import (
    cancel_unpaid_order,
    confirm_manual_payment,
)
from wg_runtime.runtime.models import (
    AuditEvent,
    Coupon,
    IntegrationOutboxEvent,
    InventoryItem,
    Order,
    Product,
    ProductVariant,
)

from tests.test_studio import owner, owner_client, site_dir  # noqa: F401  (fixtures)


@pytest.fixture
def catalog(db, settings):
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    tray = Product.objects.create(name="Copper Tea Tray", slug="copper-tea-tray")
    variant = ProductVariant.objects.create(
        product=tray, sku="TRAY", label="34 cm", price="1234567", currency="IRR"
    )
    InventoryItem.objects.create(variant=variant, sku="TRAY", available_quantity=5)
    return variant


def _coupon(**fields) -> Coupon:
    data = {"code": "NOWRUZ", "kind": Coupon.KIND_PERCENT, "value": Decimal(10), "currency": "IRR"}
    data.update(fields)
    return Coupon.objects.create(**data)


def _checkout(payload_extra: dict | None = None, *, quantity: int = 1):
    payload = {
        "provider": "card_to_card",
        "status_url": "https://shop.example/order-status/",
        "lines": [{"sku": "TRAY", "quantity": quantity}],
    }
    payload.update(payload_extra or {})
    return Client().post("/checkout/session", data=json.dumps(payload), content_type="application/json")


# -- pure rules ---------------------------------------------------------------


def test_codes_are_case_insensitive_and_accept_persian_digits():
    assert normalize_code("  nowruz۱۴۰۵ ") == "NOWRUZ1405"
    assert normalize_code("ｓａｌｅ٢") == "SALE2"
    assert normalize_code(None) == ""


def test_percent_discounts_round_down_to_whole_rials_and_cents():
    coupon = Coupon(kind=Coupon.KIND_PERCENT, value=Decimal("12.5"))
    assert discount_for(coupon, Decimal(1234567), "IRR") == Decimal("154320.00")
    assert discount_for(coupon, Decimal("10.99"), "USD") == Decimal("1.37")


def test_fixed_discounts_never_exceed_the_subtotal():
    coupon = Coupon(kind=Coupon.KIND_FIXED, value=Decimal(5000000))
    assert discount_for(coupon, Decimal(1234567), "IRR") == Decimal("1234567.00")
    assert discount_for(Coupon(kind=Coupon.KIND_FIXED, value=Decimal(200000)), Decimal(1234567), "IRR") == Decimal(
        "200000.00"
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("fields", "subtotal", "currency", "reason"),
    [
        ({"is_active": False}, "1000", "IRR", "inactive"),
        ({"starts_at": timezone.now() + timedelta(days=1)}, "1000", "IRR", "not_started"),
        ({"expires_at": timezone.now() - timedelta(seconds=1)}, "1000", "IRR", "expired"),
        ({"max_uses": 2, "used_count": 2}, "1000", "IRR", "used_up"),
        ({"min_order_amount": Decimal(5000)}, "4999", "IRR", "below_minimum"),
        ({}, "1000", "USD", "currency_mismatch"),
    ],
)
def test_every_refusal_has_a_reason(fields, subtotal, currency, reason):
    _coupon(**fields)
    with pytest.raises(CouponError) as caught:
        check_coupon("nowruz", subtotal=Decimal(subtotal), currency=currency)
    assert caught.value.reason == reason
    with pytest.raises(CouponError) as missing:
        check_coupon("NOPE-123", subtotal=Decimal(subtotal), currency=currency)
    assert missing.value.reason == "not_found"


@pytest.mark.django_db
def test_the_minimum_itself_qualifies_and_the_expiry_moment_does_not():
    now = timezone.now()
    _coupon(min_order_amount=Decimal(5000), expires_at=now + timedelta(hours=1))
    assert check_coupon("NOWRUZ", subtotal=Decimal(5000), currency="irr", now=now).discount == Decimal("500.00")
    with pytest.raises(CouponError):
        check_coupon("NOWRUZ", subtotal=Decimal(5000), currency="IRR", now=now + timedelta(hours=1))


@pytest.mark.django_db
def test_two_checkouts_cannot_both_take_the_last_use():
    _coupon(max_uses=1)
    first = check_coupon("NOWRUZ", subtotal=Decimal(1000), currency="IRR")
    second = check_coupon("NOWRUZ", subtotal=Decimal(1000), currency="IRR")  # both saw one use left
    redeem_coupon(first)
    with pytest.raises(CouponError) as caught:
        redeem_coupon(second)
    assert caught.value.reason == "used_up"
    assert Coupon.objects.get().used_count == 1


def test_jalali_dates_convert_both_ways():
    assert jalali_to_gregorian(1405, 1, 1) == (2026, 3, 21)
    assert gregorian_to_jalali(*jalali_to_gregorian(1403, 12, 30)) == (1403, 12, 30)  # leap year
    with pytest.raises(ValueError):
        jalali_to_gregorian(1404, 12, 30)
    with pytest.raises(ValueError):
        jalali_to_gregorian(1404, 7, 31)


# -- checkout -----------------------------------------------------------------


def test_checkout_applies_the_coupon_and_records_it_on_the_order(catalog):
    _coupon(value=Decimal("12.5"))
    response = _checkout({"coupon": "nowruz"}, quantity=2)
    assert response.status_code == 200, response.content
    order = Order.objects.get(order_id=response.json()["order_id"])
    assert order.subtotal_amount == Decimal("2469134.00")
    assert order.discount_amount == Decimal("308641.00")  # 12.5%, rounded down to a rial
    assert order.coupon_code == "NOWRUZ"
    assert order.total_amount == order.subtotal_amount - order.discount_amount + order.tax_amount + order.shipping_amount
    assert order.metadata["coupon"]["code"] == "NOWRUZ"
    assert Coupon.objects.get().used_count == 1
    status = Client().get(f"/orders/{order.order_id}").json()
    assert status["discount_amount"] == "308641.00" and status["coupon_code"] == "NOWRUZ"


def test_a_refused_coupon_creates_no_order_and_reserves_nothing(catalog):
    _coupon(min_order_amount=Decimal(2000000))
    response = _checkout({"coupon": "NOWRUZ"})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "invalid_coupon" and body["reason"] == "below_minimum"
    assert body["minimum"] == "2000000.00" and body["currency"] == "IRR"
    assert not Order.objects.exists()
    assert InventoryItem.objects.get().reserved_quantity == 0
    assert _checkout({"coupon": "WRONG-CODE"}).json()["reason"] == "not_found"


@pytest.mark.parametrize(
    "extra",
    [{"discount": "999999"}, {"discount_amount": "999999"}, {"total_amount": "1"}],
)
def test_client_prices_and_discounts_are_refused(catalog, extra):
    _coupon()
    response = _checkout({"coupon": "NOWRUZ", **extra})
    assert response.status_code == 400
    assert not Order.objects.exists() and Coupon.objects.get().used_count == 0
    lines = {"lines": [{"sku": "TRAY", "quantity": 1, "discount": "5"}]}
    assert _checkout(lines).status_code == 400


def test_the_usage_limit_holds_across_checkouts_and_cancelling_gives_the_use_back(catalog):
    _coupon(max_uses=1)
    first = Order.objects.get(order_id=_checkout({"coupon": "NOWRUZ"}).json()["order_id"])
    refused = _checkout({"coupon": "NOWRUZ"})
    assert refused.status_code == 400 and refused.json()["reason"] == "used_up"
    cancel_unpaid_order(order=first, actor="studio:owner", reason="no transfer")
    assert Coupon.objects.get().used_count == 0
    cancel_again = Order.objects.get(pk=first.pk)
    from wg_runtime.runtime.coupons import release_coupon

    assert release_coupon(cancel_again) is False  # only once
    assert Coupon.objects.get().used_count == 0
    assert _checkout({"coupon": "NOWRUZ"}).status_code == 200


def test_the_preview_endpoint_prices_without_counting_a_use(catalog):
    _coupon(kind=Coupon.KIND_FIXED, value=Decimal(200000))
    client = Client()
    response = client.post(
        "/coupons/check",
        data=json.dumps({"coupon": "nowruz", "lines": [{"sku": "TRAY", "quantity": 1}]}),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    assert response.json() == {
        "coupon": "NOWRUZ",
        "currency": "IRR",
        "subtotal_amount": "1234567.00",
        "discount_amount": "200000.00",
        "subtotal_after_discount": "1034567.00",
    }
    assert Coupon.objects.get().used_count == 0
    bad = client.post(
        "/coupons/check",
        data=json.dumps({"coupon": "nowruz", "lines": [{"sku": "TRAY", "quantity": 1, "price": "1"}]}),
        content_type="application/json",
    )
    assert bad.status_code == 400
    expired = client.post(
        "/coupons/check",
        data=json.dumps({"coupon": "OTHER", "lines": [{"sku": "TRAY", "quantity": 1}]}),
        content_type="application/json",
    )
    assert expired.status_code == 400 and expired.json()["reason"] == "not_found"


def test_the_discount_reaches_the_accounting_export_and_the_emails(catalog, tmp_path, monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    (site / "config.yaml").write_text(
        "version: 2\n"
        "build:\n  output_directory: ./output\n"
        "integrations:\n"
        "  payments:\n    default: card_to_card\n    providers:\n"
        "      card_to_card:\n        adapter: commerce.payment.manual\n"
        "  accounting:\n    default: books\n    providers:\n"
        "      books:\n        adapter: commerce.accounting.jsonl_exporter\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("WG_RUNTIME_CONFIG_PATH", str(site / "config.yaml"))
    monkeypatch.setenv("WG_RUNTIME_DATA_DIR", str(tmp_path / "data"))
    _coupon(kind=Coupon.KIND_FIXED, value=Decimal(34567))
    order = Order.objects.get(order_id=_checkout({"coupon": "NOWRUZ"}).json()["order_id"])
    confirm_manual_payment(order=order, actor="studio:owner")
    events = IntegrationOutboxEvent.objects.filter(provider_domain="accounting")
    assert events.exists()
    payloads = json.dumps([event.payload for event in events])
    assert '"discount_amount": "34567.00"' in payloads and '"coupon_code": "NOWRUZ"' in payloads
    from wg_runtime.runtime.integrations.outbox import process_outbox_event

    for event in events:
        process_outbox_event(event.id)
    export = (tmp_path / "data" / "accounting" / "accounting-export.jsonl").read_text(encoding="utf-8")
    assert "34567.00" in export and "NOWRUZ" in export

    from wg_runtime.runtime.emails import render_email

    _subject, body = render_email(Order.objects.get(pk=order.pk), "order_placed", "customer")
    assert "NOWRUZ" in body


# -- studio -------------------------------------------------------------------


@pytest.mark.django_db
def test_the_owner_creates_a_coupon_with_jalali_dates(site_dir, owner_client):  # noqa: F811
    response = owner_client.post(
        "/studio/coupons/new/",
        {
            "code": " yalda۱۴۰۵ ", "kind": "percent", "value": "15", "currency": "irr",
            "min_order_amount": "1000000", "max_uses": "100", "is_active": "on",
            "starts_on": "۱۴۰۵/۰۹/۳۰", "expires_on": "1405-10-01", "note": "شب یلدا",
        },
    )
    assert response.status_code == 302, response.content.decode()
    coupon = Coupon.objects.get()
    assert coupon.code == "YALDA1405" and coupon.currency == "IRR"
    tehran = coupon.starts_at.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Tehran"))
    assert (tehran.year, tehran.month, tehran.day, tehran.hour) == (2026, 12, 21, 0)
    ends = coupon.expires_at.astimezone(tehran.tzinfo)
    assert (ends.month, ends.day, ends.hour) == (12, 23, 0)  # 1 Dey is the last valid day
    assert AuditEvent.objects.filter(action="studio.create", model_name__icontains="coupon").exists()
    page = owner_client.get(f"/studio/coupons/{coupon.pk}/").content.decode()
    assert 'value="1405-09-30"' in page and 'value="1405-10-01"' in page
    listing = owner_client.get("/studio/coupons/").content.decode()
    assert "YALDA1405" in listing and "۱۵٪" in listing


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("fields", "field"),
    [
        ({"value": "150"}, "value"),
        ({"value": "0"}, "value"),
        ({"code": "a"}, "code"),
        ({"code": "taken"}, "code"),
        ({"expires_on": "1405-13-01"}, "expires_on"),
        ({"starts_on": "1405-02-01", "expires_on": "1405-01-01"}, "expires_on"),
        ({"min_order_amount": "-1"}, "min_order_amount"),
    ],
)
def test_bad_coupon_forms_are_explained(site_dir, owner_client, fields, field):  # noqa: F811
    _coupon(code="TAKEN")
    data = {"code": "GOOD-1", "kind": "percent", "value": "10", "currency": "IRR", "min_order_amount": "0"}
    data.update(fields)
    response = owner_client.post("/studio/coupons/new/", data)
    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert Coupon.objects.count() == 1


@pytest.mark.django_db
def test_turning_a_coupon_off_is_audited_and_stops_it(site_dir, owner_client):  # noqa: F811
    coupon = _coupon()
    assert owner_client.get(f"/studio/coupons/{coupon.pk}/toggle/").status_code == 405
    owner_client.post(f"/studio/coupons/{coupon.pk}/toggle/")
    assert Coupon.objects.get().is_active is False
    assert AuditEvent.objects.filter(description__contains="turned off").exists()
    with pytest.raises(CouponError):
        check_coupon("NOWRUZ", subtotal=Decimal(1000), currency="IRR")


@pytest.mark.django_db
def test_coupon_pages_need_the_owner(site_dir):  # noqa: F811
    assert Client().get("/studio/coupons/").status_code == 302


@pytest.mark.django_db
def test_the_order_page_shows_the_coupon_and_discount(site_dir, owner_client, catalog):  # noqa: F811
    _coupon()
    order_id = _checkout({"coupon": "NOWRUZ"}).json()["order_id"]
    page = owner_client.get(f"/studio/orders/{order_id}/").content.decode()
    assert "NOWRUZ" in page and "تخفیف" in page
    coupon_page = owner_client.get(f"/studio/coupons/{Coupon.objects.get().pk}/").content.decode()
    assert order_id[:10] in coupon_page



def test_the_dev_mock_refuses_coupons_and_discounts_instead_of_ignoring_them():
    from wg_runtime.mock_server import CheckoutRejected, RuntimeContext

    runtime = RuntimeContext.__new__(RuntimeContext)  # both checks run before the catalog is read
    line = [{"sku": "TRAY", "quantity": 1}]
    with pytest.raises(CheckoutRejected) as caught:
        runtime.create_checkout_session({"coupon": "NOWRUZ", "lines": line}, None)
    assert caught.value.detail == {"code": "invalid_coupon", "reason": "not_found"}
    with pytest.raises(CheckoutRejected) as forged:
        runtime.create_checkout_session({"discount_amount": "1", "lines": line}, None)
    assert "discount_amount" in forged.value.detail
