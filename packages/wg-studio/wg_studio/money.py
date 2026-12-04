"""Amounts and dates in the panel: rial by default for IRR (Toman only when the
site opts in), Jalali dates and Persian digits in the Persian panel."""

from __future__ import annotations

import os
from datetime import datetime, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.l10n import LocaleSettings, format_date, format_money, localize_digits
from django.utils import timezone, translation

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
        calendar="jalali" if is_fa else "gregorian",
        currency_display=display,
    )


def money(amount: Any, currency: Any, site: SiteInfo | None = None) -> str:
    return str(format_money(amount, currency, panel_locale(site)))


def default_currency(site: SiteInfo) -> str:
    """IRR on a Persian site, otherwise USD (the runtime's model default)."""
    site_data = site.data.get("site") if isinstance(site.data.get("site"), dict) else {}
    language = str((site_data or {}).get("language") or "")
    return "IRR" if language.lower().startswith("fa") else "USD"


def studio_zone() -> tzinfo:
    """``WG_STUDIO_TIME_ZONE`` (default Asia/Tehran), also when the runtime runs in UTC."""
    try:
        return ZoneInfo(os.environ.get("WG_STUDIO_TIME_ZONE", "Asia/Tehran").strip() or "Asia/Tehran")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.get_current_timezone()  # type: ignore[no-any-return]


def when(value: datetime | None) -> str:
    """A timestamp in the studio's time zone: date (Jalali in Persian) and HH:MM."""
    if value is None:
        return ""
    settings = panel_locale()
    local = value.astimezone(studio_zone()) if timezone.is_aware(value) else value
    return f"{format_date(local.date(), settings)} {localize_digits(local.strftime('%H:%M'), settings.digits)}"
