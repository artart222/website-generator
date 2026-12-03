"""Stock changes made by people (Django admin, studio), with an audit trail.

Every change of ``available_quantity`` or ``reserved_quantity`` made by
hand records an :class:`InventoryAdjustment` and an audit event, so the
admin panel and the studio leave the same history.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from .audit import log_audit_event
from .models import InventoryAdjustment, InventoryItem


class StockChangedError(Exception):
    """The stock changed (an order, another tab) since the form was opened."""


def record_inventory_change(
    item: InventoryItem,
    *,
    old_available: int,
    old_reserved: int,
    actor: str,
    reason: str = "",
    source: str,
    action: str,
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
        metadata={"source": source},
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
    """Set the sellable stock of one item (reserved stock belongs to orders).

    ``expected_available`` is the number the person saw; when the stock has
    changed since then (an order was placed), nothing is written and
    :class:`StockChangedError` is raised.
    """
    if available < 0:
        raise ValueError("available quantity cannot be negative")
    with transaction.atomic():
        item = InventoryItem.objects.select_for_update().get(pk=item_id)
        old_available = int(item.available_quantity)
        old_reserved = int(item.reserved_quantity)
        if expected_available is not None and expected_available != old_available:
            raise StockChangedError(item.sku)
        item.available_quantity = available
        item.save(update_fields=["available_quantity", "updated_at"])
        record_inventory_change(
            item,
            old_available=old_available,
            old_reserved=old_reserved,
            actor=actor,
            reason=reason,
            source=source,
            action=action,
        )
    return item  # type: ignore[no-any-return]  # untyped Django ORM
