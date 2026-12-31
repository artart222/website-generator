"""Localization helpers: language/direction, Unicode slugs, digits, money, dates.

The site's language settings live under ``site``::

    site:
      language: fa          # BCP 47 language of the content (html lang)
      direction: auto       # auto | rtl | ltr  (auto: rtl for fa, ar, he, ...)
      locale: auto          # auto | fa-IR | en-US ... (number/date formatting)
      digits: auto          # auto | persian | latin  (auto: persian for fa)
      calendar: auto        # auto | jalali | gregorian (auto: jalali for fa)
      currency_display: auto  # auto | rial | toman | code (auto: rial for fa)

Digits, money and dates come from :mod:`wg_contracts.l10n` (shared with the
order runtime and the studio); slugs are made here.
"""

from __future__ import annotations

import re
from typing import Any

from wg_contracts.l10n import (  # re-exported: core.l10n is the generator's API
    _TO_LATIN,
    ARABIC_INDIC_DIGITS,
    CURRENCY_LABELS,
    DEFAULT_LOCALES,
    GREGORIAN_MONTHS_EN,
    GREGORIAN_MONTHS_FA,
    JALALI_MONTHS_EN,
    JALALI_MONTHS_FA,
    LATIN_DIGITS,
    PERSIAN_DECIMAL_SEPARATOR,
    PERSIAN_DIGITS,
    PERSIAN_THOUSANDS_SEPARATOR,
    RTL_LANGUAGES,
    LocaleSettings,
    format_date,
    format_money,
    format_number,
    gregorian_to_jalali,
    is_date_only,
    iso_date,
    locale_settings_from_config,
    localize_digits,
    parse_date,
    parse_datetime,
    primary_language,
    sitemap_lastmod,
    to_latin_digits,
    to_persian_digits,
    to_utc,
)

from .slugify_legacy import legacy_slugify as _slugify

__all__ = [
    "ARABIC_INDIC_DIGITS",
    "CURRENCY_LABELS",
    "DEFAULT_LOCALES",
    "GREGORIAN_MONTHS_EN",
    "GREGORIAN_MONTHS_FA",
    "JALALI_MONTHS_EN",
    "JALALI_MONTHS_FA",
    "LATIN_DIGITS",
    "PERSIAN_DECIMAL_SEPARATOR",
    "PERSIAN_DIGITS",
    "PERSIAN_THOUSANDS_SEPARATOR",
    "RTL_LANGUAGES",
    "LocaleSettings",
    "format_date",
    "format_money",
    "format_number",
    "gregorian_to_jalali",
    "is_date_only",
    "iso_date",
    "locale_settings_from_config",
    "localize_digits",
    "make_slug",
    "parse_date",
    "parse_datetime",
    "primary_language",
    "sitemap_lastmod",
    "slug_style_from_config",
    "to_latin_digits",
    "to_persian_digits",
    "to_utc",
]


# -- slugs ---------------------------------------------------------------------

_LATIN_OR_COMMON = re.compile(r"^[\s\x00-\u024f\u1e00-\u1eff\u2000-\u206f]*$")
_ARABIC_TO_PERSIAN_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه"})


def make_slug(text: Any, style: str = "auto") -> str:
    """Slugify ``text``.

    ``auto`` (default) keeps Latin text exactly as before (``Café`` ->
    ``cafe``) but keeps non-Latin scripts readable instead of
    transliterating them into nonsense (``سلام دنیا`` -> ``سلام-دنیا``, not
    ``slm-dny``). Persian text is normalized: Arabic ي/ك become Persian ی/ک,
    the zero-width non-joiner is removed (``می‌خواهم`` -> ``میخواهم``), and
    Persian/Arabic digits become Latin digits.
    """
    value = str(text or "")
    style = (style or "auto").lower()
    if style == "ascii":
        return str(_slugify(value))
    if style == "auto" and _LATIN_OR_COMMON.match(value):
        return str(_slugify(value))
    value = value.replace("\u200c", "").replace("\u200d", "")
    value = value.translate(_ARABIC_TO_PERSIAN_LETTERS).translate(_TO_LATIN)
    return str(_slugify(value, allow_unicode=True))


def slug_style_from_config(config: Any) -> str:
    style = str(config.get("content.slug_style", "auto") or "auto").lower()
    return style if style in {"auto", "ascii", "unicode"} else "auto"
