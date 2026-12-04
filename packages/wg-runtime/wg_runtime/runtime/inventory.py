"""Stock changes made by people (Django admin, studio), with an audit trail.

Every change of ``available_quantity`` or ``reserved_quantity`` made by
hand records an :class:`InventoryAdjustment` and an audit event, so the
admin panel and the studio leave the same history.

Reserved stock is what the seller holds back for open orders (waiting for
payment, or paid and not sent yet). :func:`set_stock` lets a person
correct it: never below zero, and below what open orders need only with an
explicit confirmation, which is recorded.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Sum

from .audit import log_audit_event
from .models import InventoryAdjustment, InventoryItem, Order, OrderLine

# Orders that still hold their items: not paid yet (also after a failed
# payment, which the shopper may retry), or paid and not sent.
OPEN_ORDER_STATUSES = (Order.STATUS_PENDING_PAYMENT, Order.STATUS_FAILED, Order.STATUS_PAID)

# OrderLine.metadata["stock"]["state"]
STOCK_RESERVED = "reserved"
STOCK_RELEASED = "released"
STOCK_CONSUMED = "consumed"
STOCK_UNTRACKED = "untracked"


class StockChangedError(Exception):
    """The stock changed (an order, another tab) since the form was opened."""


class OutOfStockError(Exception):
    """Checkout asked for more than is available to sell."""

    def __init__(self, shortages: dict[str, int]) -> None:
        super().__init__(", ".join(f"{sku} ({available} left)" for sku, available in sorted(shortages.items())))
        self.shortages = shortages


class BelowOpenOrdersError(Exception):
    """The reserved quantity would be lower than what open orders need."""

    def __init__(self, needed: int) -> None:
        super().__init__(needed)
        self.needed = needed


def open_order_demand(variant_id: int) -> int:
    """Units of this variant in open orders (see :data:`OPEN_ORDER_STATUSES`)."""
    total = OrderLine.objects.filter(variant_id=variant_id, order__status__in=OPEN_ORDER_STATUSES).aggregate(
        total=Sum("quantity")
    )["total"]
    return int(total or 0)


def record_inventory_change(
    item: InventoryItem,
    *,
    old_available: int,
    old_reserved: int,
    actor: str,
    reason: str = "",
    source: str,
    action: str,
    extra: dict[str, Any] | None = None,
) -> InventoryAdjustment | None:
    """Record a change already saved on ``item``; None when nothing changed."""
    new_available = int(item.available_quantity)
    new_reserved = int(item.reserved_quantity)
    if old_available == new_available and old_reserved == new_reserved:
        return None
    delta_available = new_available - old_available
    delta_reserved = new_reserved - old_reserved
    adjustment = InventoryAdjustment.objects.create(
        inventory_item=item,
        old_available_quantity=old_available,
        new_available_quantity=new_available,
        delta_available_quantity=delta_available,
        old_reserved_quantity=old_reserved,
        new_reserved_quantity=new_reserved,
        delta_reserved_quantity=delta_reserved,
        actor=actor,
        reason=reason,
        metadata={"source": source, **(extra or {})},
    )
    metadata: dict[str, Any] = {
        "source": source,
        "sku": item.sku,
        "old_available_quantity": old_available,
        "new_available_quantity": new_available,
        "delta_available_quantity": delta_available,
        "old_reserved_quantity": old_reserved,
        "new_reserved_quantity": new_reserved,
        "delta_reserved_quantity": delta_reserved,
        "reason": reason,
        **(extra or {}),
    }
    log_audit_event(
        action=action,
        actor=actor,
        model_name="InventoryItem",
        object_id=str(item.pk),
        description=f"Adjusted stock for {item.sku}.",
        metadata=metadata,
    )
    return adjustment  # type: ignore[no-any-return]  # untyped Django ORM


def set_stock(
    item_id: int,
    *,
    available: int | None,
    reserved: int | None = None,
    expected_available: int | None = None,
    expected_reserved: int | None = None,
    allow_below_open_orders: bool = False,
    actor: str,
    reason: str = "",
    source: str = "studio",
    action: str = "studio.inventory_adjust",
) -> InventoryItem:
    """Set the sellable and/or reserved stock of one item in one locked step.

    ``None`` leaves a number as it is. ``expected_*`` are the numbers the
    person saw; when the stock has changed since then (an order, another
    tab), nothing is written and :class:`StockChangedError` is raised.
    A reserved quantity below what open orders need raises
    :class:`BelowOpenOrdersError` unless ``allow_below_open_orders`` is
    set; the confirmation is then kept in the stock history.
    """
    if available is not None and available < 0:
        raise ValueError("available quantity cannot be negative")
    if reserved is not None and reserved < 0:
        raise ValueError("reserved quantity cannot be negative")
    with transaction.atomic():
        item = InventoryItem.objects.select_for_update().get(pk=item_id)
        old_available = int(item.available_quantity)
        old_reserved = int(item.reserved_quantity)
        if expected_available is not None and expected_available != old_available:
            raise StockChangedError(item.sku)
        if expected_reserved is not None and expected_reserved != old_reserved:
            raise StockChangedError(item.sku)
        extra: dict[str, Any] = {}
        fields = ["updated_at"]
        if available is not None:
            item.available_quantity = available
            fields.append("available_quantity")
        if reserved is not None and reserved != old_reserved:
            needed = open_order_demand(item.variant_id)
            if reserved < needed:
                if not allow_below_open_orders:
                    raise BelowOpenOrdersError(needed)
                extra = {"below_open_orders": True, "open_order_quantity": needed}
            item.reserved_quantity = reserved
            fields.append("reserved_quantity")
        item.save(update_fields=fields)
        record_inventory_change(
            item,
            old_available=old_available,
            old_reserved=old_reserved,
            actor=actor,
            reason=reason,
            source=source,
            action=action,
            extra=extra,
        )
    return item  # type: ignore[no-any-return]  # untyped Django ORM


def set_available_quantity(
    item_id: int,
    *,
    available: int,
    expected_available: int | None,
    actor: str,
    reason: str = "",
    source: str = "studio",
    action: str = "studio.inventory_adjust",
) -> InventoryItem:
    """Set only the sellable stock of one item (see :func:`set_stock`)."""
    return set_stock(
        item_id,
        available=available,
        expected_available=expected_available,
        actor=actor,
        reason=reason,
        source=source,
        action=action,
    )


# -- automatic reservations by orders -------------------------------------------
#
# Checkout moves the ordered quantity from "available" to "reserved" in the
# same transaction that creates the order, with the stock rows locked
# (select_for_update, in a fixed order so two checkouts cannot deadlock).
# The order's status changes then settle it:
#
#   cancelled                      -> released (back to available)
#   refunded before it was sent    -> released
#   fulfilled (sent)               -> consumed (leaves reserved)
#
# Unpaid orders are never cancelled automatically, so their stock stays
# reserved until the seller cancels them. Variants without an InventoryItem
# are not stock-tracked and are never limited.


def _locked_items(variant_ids: list[int]) -> dict[int, InventoryItem]:
    items = InventoryItem.objects.select_for_update().filter(variant_id__in=variant_ids).order_by("pk")
    return {int(item.variant_id): item for item in items}


def reserve_order_stock(order: Order, *, actor: str = "checkout") -> None:
    """Reserve every tracked line of a new order, or raise :class:`OutOfStockError`.

    Must run inside the transaction that creates the order.
    """
    lines = list(order.lines.select_related(None).order_by("pk"))
    needed: dict[int, int] = {}
    for line in lines:
        if line.variant_id:
            needed[int(line.variant_id)] = needed.get(int(line.variant_id), 0) + int(line.quantity)
    items = _locked_items(list(needed))
    shortages = {
        item.sku: int(item.available_quantity)
        for variant_id, item in items.items()
        if needed[variant_id] > int(item.available_quantity)
    }
    if shortages:
        raise OutOfStockError(shortages)
    for line in lines:
        item = items.get(int(line.variant_id or 0))
        if item is None:
            line.metadata = {**(line.metadata or {}), "stock": {"state": STOCK_UNTRACKED}}
            line.save(update_fields=["metadata"])
            continue
        old_available, old_reserved = int(item.available_quantity), int(item.reserved_quantity)
        item.available_quantity = old_available - int(line.quantity)
        item.reserved_quantity = old_reserved + int(line.quantity)
        item.save(update_fields=["available_quantity", "reserved_quantity", "updated_at"])
        record_inventory_change(
            item, old_available=old_available, old_reserved=old_reserved, actor=actor,
            reason=f"order {order.order_id}", source="order", action="order.stock_reserved",
            extra={"order_id": order.order_id},
        )
        line.metadata = {
            **(line.metadata or {}),
            "stock": {"state": STOCK_RESERVED, "item_id": item.pk, "quantity": int(line.quantity)},
        }
        line.save(update_fields=["metadata"])


def _settle(order: Order, *, release: bool, actor: str, reason: str) -> int:
    """Release (back to available) or consume the reserved lines of ``order``."""
    lines = [
        line for line in order.lines.order_by("pk")
        if (line.metadata or {}).get("stock", {}).get("state") == STOCK_RESERVED
    ]
    if not lines:
        return 0
    item_ids = sorted({int(line.metadata["stock"]["item_id"]) for line in lines})
    items = {item.pk: item for item in InventoryItem.objects.select_for_update().filter(pk__in=item_ids).order_by("pk")}
    settled = 0
    for line in lines:
        stock = dict(line.metadata["stock"])
        item = items.get(int(stock["item_id"]))
        quantity = int(stock.get("quantity", line.quantity))
        if item is not None:
            old_available, old_reserved = int(item.available_quantity), int(item.reserved_quantity)
            item.reserved_quantity = max(0, old_reserved - quantity)
            if release:
                item.available_quantity = old_available + quantity
            item.save(update_fields=["available_quantity", "reserved_quantity", "updated_at"])
            record_inventory_change(
                item, old_available=old_available, old_reserved=old_reserved, actor=actor,
                reason=f"order {order.order_id}: {reason}", source="order",
                action="order.stock_released" if release else "order.stock_consumed",
                extra={"order_id": order.order_id},
            )
        stock["state"] = STOCK_RELEASED if release else STOCK_CONSUMED
        line.metadata = {**(line.metadata or {}), "stock": stock}
        line.save(update_fields=["metadata"])
        settled += quantity
    return settled


def release_order_stock(order: Order, *, actor: str, reason: str = "") -> int:
    """Give the order's reserved units back to available stock (cancel, refund before sending)."""
    return _settle(order, release=True, actor=actor, reason=reason or "released")


def consume_order_stock(order: Order, *, actor: str, reason: str = "") -> int:
    """The order's units left the shop (sent): they leave the reserved count."""
    return _settle(order, release=False, actor=actor, reason=reason or "sent")


def apply_order_transition(order: Order, current: str, target: str, *, actor: str) -> None:
    """Settle reserved stock for a status change (called by the order state machine)."""
    if target == Order.STATUS_CANCELLED:
        release_order_stock(order, actor=actor, reason="order cancelled")
        from .coupons import release_coupon

        release_coupon(order)  # a cancelled order gives its coupon use back
    elif target == Order.STATUS_REFUNDED and current == Order.STATUS_PAID:
        release_order_stock(order, actor=actor, reason="refunded before it was sent")
    elif target == Order.STATUS_FULFILLED:
        consume_order_stock(order, actor=actor, reason="order sent")
