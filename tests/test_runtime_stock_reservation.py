"""Checkout reserves stock; the order's status releases or consumes it (item 4.7)."""

from __future__ import annotations

import json

import pytest
from django.test import Client
from wg_runtime.runtime.integrations.services import (
    cancel_unpaid_order,
    confirm_manual_payment,
    mark_order_fulfilled,
)
from wg_runtime.runtime.integrations.state_machine import transition_order_status
from wg_runtime.runtime.inventory import open_order_demand
from wg_runtime.runtime.models import (
    InventoryAdjustment,
    InventoryItem,
    Order,
    Product,
    ProductVariant,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _catalog(settings):
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    tray = Product.objects.create(name="Copper Tea Tray", slug="copper-tea-tray")
    cups = Product.objects.create(name="Glass Cups", slug="glass-cups")
    gift = Product.objects.create(name="Gift Card", slug="gift-card")
    tray_variant = ProductVariant.objects.create(
        product=tray, sku="TRAY", label="34 cm", price="3290000", currency="IRR"
    )
    cups_variant = ProductVariant.objects.create(
        product=cups, sku="CUPS", label="6 pcs", price="1250000", currency="IRR"
    )
    # no InventoryItem: not stock-tracked
    ProductVariant.objects.create(product=gift, sku="GIFT", label="", price="500000", currency="IRR")
    InventoryItem.objects.create(variant=tray_variant, sku="TRAY", available_quantity=3)
    InventoryItem.objects.create(variant=cups_variant, sku="CUPS", available_quantity=10)


def _checkout(lines: list[dict], *, client: Client | None = None):
    return (client or Client()).post(
        "/checkout/session",
        data=json.dumps(
            {
                "provider": "card_to_card",
                "status_url": "https://shop.example/order-status/",
                "lines": lines,
            }
        ),
        content_type="application/json",
    )


def _stock(sku: str) -> tuple[int, int]:
    item = InventoryItem.objects.get(sku=sku)
    return item.available_quantity, item.reserved_quantity


def test_multi_item_cart_is_priced_by_the_server_and_reserves_each_line():
    response = _checkout(
        [
            {"sku": "TRAY", "quantity": 2},
            {"sku": "CUPS", "quantity": 1},
            {"sku": "GIFT", "quantity": 4},
            {"sku": "CUPS", "quantity": 2},  # the same item twice is merged
        ]
    )
    assert response.status_code == 200, response.content
    order = Order.objects.get(order_id=response.json()["order_id"])
    lines = {line.sku: line for line in order.lines.all()}
    assert {sku: line.quantity for sku, line in lines.items()} == {"TRAY": 2, "CUPS": 3, "GIFT": 4}
    assert order.subtotal_amount == 2 * 3290000 + 3 * 1250000 + 4 * 500000
    assert _stock("TRAY") == (1, 2) and _stock("CUPS") == (7, 3)
    assert lines["TRAY"].metadata["stock"]["state"] == "reserved"
    assert lines["GIFT"].metadata["stock"] == {"state": "untracked"}
    assert InventoryAdjustment.objects.filter(metadata__source="order").count() == 2


def test_client_prices_are_not_accepted():
    response = _checkout([{"sku": "TRAY", "quantity": 1, "price": "1"}])
    assert response.status_code == 400
    assert not Order.objects.exists()


def test_not_enough_stock_writes_nothing():
    _checkout([{"sku": "TRAY", "quantity": 2}])
    response = _checkout([{"sku": "CUPS", "quantity": 1}, {"sku": "TRAY", "quantity": 2}])
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "out_of_stock" and body["available"] == {"TRAY": 1}
    assert Order.objects.count() == 1  # the second order was rolled back as a whole
    assert _stock("CUPS") == (10, 0) and _stock("TRAY") == (1, 2)


def test_cancelling_an_unpaid_order_releases_its_stock_once():
    order = Order.objects.get(order_id=_checkout([{"sku": "TRAY", "quantity": 3}]).json()["order_id"])
    assert _stock("TRAY") == (0, 3)
    assert _checkout([{"sku": "TRAY", "quantity": 1}]).status_code == 409  # sold out
    cancel_unpaid_order(order=order, actor="studio:owner", reason="no transfer")
    assert _stock("TRAY") == (3, 0)
    assert order.lines.get().metadata["stock"]["state"] == "released"
    assert open_order_demand(order.lines.get().variant_id) == 0
    # settling again (e.g. a repeated transition hook) changes nothing
    from wg_runtime.runtime.inventory import release_order_stock

    assert release_order_stock(order, actor="test") == 0
    assert _stock("TRAY") == (3, 0)


def test_sending_a_paid_order_consumes_the_reservation():
    order = Order.objects.get(order_id=_checkout([{"sku": "TRAY", "quantity": 2}]).json()["order_id"])
    confirm_manual_payment(order=order, actor="studio:owner", reference="r-1")
    assert _stock("TRAY") == (1, 2)  # paid: still reserved until it is sent
    mark_order_fulfilled(order=Order.objects.get(pk=order.pk), actor="studio:owner")
    assert _stock("TRAY") == (1, 0)
    assert order.lines.get().metadata["stock"]["state"] == "consumed"


def test_refund_before_sending_releases_stock():
    order = Order.objects.get(order_id=_checkout([{"sku": "TRAY", "quantity": 1}]).json()["order_id"])
    confirm_manual_payment(order=order, actor="studio:owner")
    order = Order.objects.get(pk=order.pk)
    transition_order_status(order=order, next_status=Order.STATUS_REFUNDED, actor="studio:owner", reason="refunded")
    assert _stock("TRAY") == (3, 0)


def test_failed_payment_keeps_the_reservation_and_nothing_auto_cancels():
    order = Order.objects.get(order_id=_checkout([{"sku": "TRAY", "quantity": 1}]).json()["order_id"])
    transition_order_status(order=order, next_status=Order.STATUS_FAILED, actor="test", reason="gateway said no")
    assert _stock("TRAY") == (2, 1)
    assert open_order_demand(order.lines.get().variant_id) == 1
    order.refresh_from_db()
    assert order.status == Order.STATUS_FAILED
