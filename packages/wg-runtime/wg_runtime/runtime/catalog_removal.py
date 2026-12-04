"""Removing products and variants without breaking orders.

A variant that an order line points to, or that has reserved stock, is
never deleted: it is *archived* (unpublished, so it can no longer be bought
or listed, and marked with ``metadata["archived_at"]``). Its orders keep
their link to it. Only products and variants that no order ever used are
deleted, together with their stock record. Every step is audited.

Orders themselves are never deleted here: they are the seller's record of
what was sold and paid, and they leave the workflow only through the
order state machine (cancel, refund).
"""

from __future__ import annotations

from typing import Any, Literal

from django.db import transaction
from django.utils import timezone

from .audit import log_audit_event
from .models import InventoryItem, OrderLine, Product, ProductVariant

Outcome = Literal["deleted", "archived"]


def is_archived(obj: Product | ProductVariant) -> bool:
    return bool((obj.metadata or {}).get("archived_at"))


def _reserved(variant_ids: list[int]) -> int:
    return sum(
        int(value or 0)
        for value in InventoryItem.objects.filter(variant_id__in=variant_ids).values_list(
            "reserved_quantity", flat=True
        )
    )


def usage(variant_ids: list[int]) -> dict[str, int]:
    """How many order lines and reserved units point to these variants."""
    return {
        "order_lines": OrderLine.objects.filter(variant_id__in=variant_ids).count(),
        "reserved": _reserved(variant_ids),
    }


def in_use(variant_ids: list[int]) -> bool:
    counts = usage(variant_ids)
    return bool(counts["order_lines"] or counts["reserved"])


def _archive(obj: Product | ProductVariant, actor: str) -> None:
    obj.is_published = False
    obj.metadata = {**(obj.metadata or {}), "archived_at": timezone.now().isoformat(), "archived_by": actor}
    obj.save(update_fields=["is_published", "metadata", "updated_at"])


def _snapshot(variant: ProductVariant) -> dict[str, Any]:
    item = InventoryItem.objects.filter(variant=variant).first()
    return {
        "sku": variant.sku,
        "label": variant.label,
        "price": str(variant.price),
        "currency": variant.currency,
        "available_quantity": int(item.available_quantity) if item else 0,
    }


def remove_variant(variant_id: int, *, actor: str, source: str = "studio") -> Outcome:
    """Delete the variant, or archive it when an order uses it."""
    with transaction.atomic():
        variant = ProductVariant.objects.select_for_update().select_related("product").get(pk=variant_id)
        counts = usage([variant.pk])
        snapshot = _snapshot(variant)
        outcome: Outcome
        if counts["order_lines"] or counts["reserved"]:
            _archive(variant, actor)
            outcome = "archived"
        else:
            variant.delete()
            outcome = "deleted"
        log_audit_event(
            action=f"{source}.variant_{outcome}",
            actor=actor,
            model_name="ProductVariant",
            object_id=str(variant_id),
            description=f"Variant {snapshot['sku']} {outcome}.",
            metadata={"source": source, "product": variant.product.slug, **snapshot, **counts},
        )
    return outcome


def remove_product(product_id: int, *, actor: str, source: str = "studio") -> Outcome:
    """Delete the product with its variants, or archive it when any of them is used by an order.

    When archived, the variants no order used are left as they are (hidden
    with the product); nothing that an order points to is removed.
    """
    with transaction.atomic():
        product = Product.objects.select_for_update().get(pk=product_id)
        variants = list(ProductVariant.objects.select_for_update().filter(product=product).order_by("pk"))
        ids = [variant.pk for variant in variants]
        counts = usage(ids)
        metadata: dict[str, Any] = {
            "source": source,
            "slug": product.slug,
            "name": product.name,
            "variants": [_snapshot(variant) for variant in variants],
            **counts,
        }
        outcome: Outcome
        if counts["order_lines"] or counts["reserved"]:
            _archive(product, actor)
            outcome = "archived"
        else:
            product.delete()
            outcome = "deleted"
        log_audit_event(
            action=f"{source}.product_{outcome}",
            actor=actor,
            model_name="Product",
            object_id=str(product_id),
            description=f"Product {metadata['slug']} {outcome}.",
            metadata=metadata,
        )
    return outcome


def unarchive(obj: Product | ProductVariant, *, actor: str, source: str = "studio") -> None:
    """Take an item out of the archive. It stays unpublished until the owner publishes it."""
    with transaction.atomic():
        metadata = dict(obj.metadata or {})
        metadata.pop("archived_at", None)
        metadata.pop("archived_by", None)
        obj.metadata = metadata
        obj.save(update_fields=["metadata", "updated_at"])
        name = obj.__class__.__name__
        log_audit_event(
            action=f"{source}.{name.lower()}_unarchived",
            actor=actor,
            model_name=name,
            object_id=str(obj.pk),
            description=f"{name} {obj} taken out of the archive.",
            metadata={"source": source},
        )
