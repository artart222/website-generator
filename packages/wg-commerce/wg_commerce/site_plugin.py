"""Build-time side of ``wg-commerce``: the plugin the extension registers.

This module imports ``wg-core`` and is only loaded by a site build (through
:meth:`wg_commerce.extension.CommerceExtension.register_plugins`). The
runtime adapters in :mod:`wg_commerce.extension` do not need it.
"""

from __future__ import annotations

from html import escape
from typing import Any

from core.l10n import LocaleSettings, format_money, make_slug, slug_style_from_config
from plugins.base_plugin import BasePlugin

from .catalog import catalog_entries
from .presentation import product_context


def is_product_page(page: Any) -> bool:
    return getattr(page, "model_name", "") == "product" or getattr(page, "page_type", "") == "product"


def card_meta(page: Any, locale: LocaleSettings) -> str:
    """Price and stock badges for a listing card (empty when the page has neither)."""
    metadata = getattr(page, "metadata", None) or {}
    price = metadata.get("price")
    currency = str(metadata.get("currency", "")).strip().upper()
    availability = str(metadata.get("availability", "")).strip()
    parts: list[str] = []
    price_text = format_money(price, currency, locale) if price not in (None, "") else ""
    if price_text:
        parts.append(f"<span class='collection-index__price'>{escape(price_text)}</span>")
    if availability:
        parts.append(
            "<span class='collection-index__availability'>"
            f"{escape(availability.replace('_', ' '))}</span>"
        )
    return f"<div class='collection-index__meta'>{''.join(parts)}</div>" if parts else ""


def card_buy_action(page: Any, translator: Any) -> str:
    """The "Buy now" link of a product card, pointing at the purchase panel."""
    if not is_product_page(page):
        return ""
    url = escape(page.get_root_rel_url())
    label = translator("commerce.buy_now") if translator is not None else "Buy now"
    return (
        "<a class='collection-index__action collection-index__action--secondary' "
        f"href='{url}#purchase-panel'>{escape(label)}</a>"
    )


class CommercePlugin(BasePlugin):
    """Adds product prices to pages and listing cards, and runtime catalog products."""

    def load_collection_entries(
        self,
        collection_name: str = "",
        collection_config: dict | None = None,
        snapshot: dict[str, Any] | None = None,
        config: Any = None,
        **kwargs: Any,
    ) -> list[dict[str, Any]] | None:
        style = slug_style_from_config(config) if config is not None else "auto"

        def slugify(text: str) -> str:
            return make_slug(text, style)

        return catalog_entries(collection_name, collection_config or {}, snapshot, slugify)

    def collection_card(
        self, page: Any = None, locale: LocaleSettings | None = None, translator: Any = None, **kwargs: Any
    ) -> dict[str, str] | None:
        if page is None:
            return None
        return {
            "meta": card_meta(page, locale or LocaleSettings()),
            "actions": card_buy_action(page, translator),
        }

    def modify_template_context(
        self, page: Any = None, context: dict | None = None, **kwargs: Any
    ) -> dict[str, Any] | None:
        if page is None:
            return None
        model_data = getattr(page, "model_data", None) or {}
        metadata = getattr(page, "metadata", None) or {}
        return product_context(model_data, metadata)
