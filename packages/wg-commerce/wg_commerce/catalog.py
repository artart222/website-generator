"""Products from a runtime catalog snapshot, as page metadata (no wg-core imports).

``wg-core`` fetches the snapshot through its ``CatalogSourcePort`` and asks
extensions for the entries of a ``runtime_catalog`` collection; this module
is the commerce answer. Moved out of ``core.discovery`` (Phase 4a, 4.3).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from copy import deepcopy
from typing import Any

RUNTIME_CATALOG = "runtime_catalog"

logger = logging.getLogger(__name__)


def _filled(value: Any) -> bool:
    return value is not None and value != ""


def normalize_product(
    product: dict[str, Any], collection_cfg: dict, slugify: Callable[[str], str]
) -> dict[str, Any] | None:
    """Page metadata for one snapshot product, or None when it has no name."""
    runtime_metadata = product.get("metadata", {})
    if not isinstance(runtime_metadata, dict):
        runtime_metadata = {}

    raw_variants = product.get("variants", [])
    variants = [deepcopy(v) for v in raw_variants if isinstance(v, dict)] if isinstance(raw_variants, list) else []
    first_variant: dict[str, Any] = variants[0] if variants else {}

    name = str(product.get("name", product.get("title", ""))).strip()
    if not name:
        logger.warning("Skipping runtime catalog product with missing name/title.")
        return None

    slug = str(product.get("slug", "")).strip() or slugify(name)
    description = str(product.get("description", "")).strip()
    summary = str(product.get("summary", description)).strip()

    sku_value = product.get("sku")
    if not _filled(sku_value):
        sku_value = first_variant.get("sku", "")
    price_value = product.get("price")
    if not _filled(price_value):
        price_value = first_variant.get("price")
    currency_value = (
        product.get("currency") or first_variant.get("currency", "") or runtime_metadata.get("currency", "")
    )
    availability_value = product.get("availability", runtime_metadata.get("availability", "in_stock"))
    page_type = str(product.get("type", collection_cfg.get("model", "product"))).strip() or "product"
    layout_value = product.get("layout") or collection_cfg.get("layout") or runtime_metadata.get("layout", "")

    normalized = deepcopy(runtime_metadata)
    normalized["title"] = name
    normalized["slug"] = slug
    normalized["summary"] = summary
    normalized["description"] = description
    normalized["type"] = page_type
    normalized["model"] = str(collection_cfg.get("model", "product"))
    normalized["variants"] = variants
    if layout_value:
        normalized["layout"] = str(layout_value)
    if _filled(sku_value):
        normalized["sku"] = str(sku_value)
    if _filled(price_value):
        normalized["price"] = price_value
    if _filled(currency_value):
        normalized["currency"] = str(currency_value)
    if _filled(availability_value):
        normalized["availability"] = str(availability_value)
    return normalized


def catalog_entries(
    collection_name: str,
    collection_cfg: dict,
    snapshot: dict[str, Any] | None,
    slugify: Callable[[str], str],
) -> list[dict[str, Any]] | None:
    """Page metadata for every product in ``snapshot``.

    None when the collection is not a ``runtime_catalog`` one (another
    extension may own it); an empty list when the snapshot is missing or has
    no product list (with a warning, as before).
    """
    if str(collection_cfg.get("type", "")).strip() != RUNTIME_CATALOG:
        return None
    if snapshot is None:
        logger.warning("No runtime catalog snapshot available for collection '%s'.", collection_name)
        return []
    products = snapshot.get("products")
    if not isinstance(products, list):
        logger.warning(
            "Runtime catalog snapshot for collection '%s' does not contain products list.",
            collection_name,
        )
        return []
    entries = []
    for product in products:
        if isinstance(product, dict):
            entry = normalize_product(product, collection_cfg, slugify)
            if entry is not None:
                entries.append(entry)
    return entries
