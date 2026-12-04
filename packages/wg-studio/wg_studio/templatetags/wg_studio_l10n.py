"""Numbers and dates in the panel's language: Persian digits and Jalali dates in Persian."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from django import template
from wg_contracts.l10n import format_number

from ..money import panel_locale
from ..money import when as _when

register = template.Library()


@register.filter
def num(value: Any) -> str:
    """``1250`` -> ``۱٬۲۵۰`` in the Persian panel, ``1,250`` in English."""
    return str(format_number(0 if value is None else value, panel_locale()))


@register.filter
def when(value: datetime | None) -> str:
    """A timestamp in the studio's time zone (Jalali date in Persian) and HH:MM."""
    return _when(value)
