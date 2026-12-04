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

# Orders that still need their items: not paid yet, or paid and not sent.
OPEN_ORDER_STATUSES = (Order.STATUS_PENDING_PAYMENT, Order.STATUS_PAID)


class StockChangedError(Exception):
    """The stock changed (an order, another tab) since the form was opened."""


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
