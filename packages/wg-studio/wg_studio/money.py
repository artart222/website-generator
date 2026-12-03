"""Amounts in the panel: rial by default for IRR, Toman only when the site opts in."""

from __future__ import annotations

from typing import Any

from core.l10n import LocaleSettings, format_money
from django.utils import translation

from .sitefiles import SiteInfo


def panel_locale(site: SiteInfo | None = None) -> LocaleSettings:
    """Number and money settings for the panel language, using the site's currency display."""
    language = translation.get_language() or "fa"
    is_fa = language.startswith("fa")
    site_data = site.data.get("site") if site and isinstance(site.data.get("site"), dict) else {}
    display = str((site_data or {}).get("currency_display") or "auto").lower()
    if display not in {"toman", "rial", "code"}:
        display = "rial"
    return LocaleSettings(
        language="fa" if is_fa else "en",
        direction="rtl" if is_fa else "ltr",
        locale="fa-IR" if is_fa else "en-US",
        digits="persian" if is_fa else "latin",
        currency_display=display,
    )


def money(amount: Any, currency: Any, site: SiteInfo | None = None) -> str:
    return format_money(amount, currency, panel_locale(site))


def default_currency(site: SiteInfo) -> str:
    """IRR on a Persian site, otherwise USD (the runtime's model default)."""
    site_data = site.data.get("site") if isinstance(site.data.get("site"), dict) else {}
    language = str((site_data or {}).get("language") or "")
    return "IRR" if language.lower().startswith("fa") else "USD"
