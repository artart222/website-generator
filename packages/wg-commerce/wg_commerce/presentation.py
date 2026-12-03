"""Display helpers for product prices and stock (no wg-core imports)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

PRODUCT_CONTEXT_KEYS = (
    "page_price",
    "page_compare_price",
    "page_price_display",
    "page_compare_price_display",
    "page_currency",
    "page_availability_label",
)


def format_price_display(value: Any) -> str:
    """Render a price value for human display (thousands separators, etc.)."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.0f}" if value.is_integer() else f"{value:,.2f}"
    if isinstance(value, str):
        return value.strip()
    return str(value)


def product_context(model_data: Mapping[str, Any], metadata: Mapping[str, Any]) -> dict[str, Any]:
    """The price/currency/stock template keys for one page.

    Values come from the page's model data first, then its front matter.
    ``wg-core`` no longer adds these keys; the ``wg-commerce`` plugin does.
    """

    def value(key: str, default: Any = None) -> Any:
        return model_data.get(key, metadata.get(key, default))

    price = value("price")
    compare = value("price_compare_at")
    return {
        "page_price": price,
        "page_compare_price": compare,
        "page_price_display": format_price_display(price),
        "page_compare_price_display": format_price_display(compare),
        "page_currency": str(value("currency", "")),
        "page_availability_label": str(value("availability", "")).replace("_", " "),
    }
