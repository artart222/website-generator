"""Template tags and filters available in every theme template.

Registered as a Django template *builtin* by :class:`DjangoTemplateEngine`, so
themes use them without ``{% load %}``.
"""

from __future__ import annotations

from typing import Any

from core import l10n
from core.i18n import build_translator
from core.l10n import LocaleSettings
from core.urls import absolute_url as _absolute_url
from core.urls import with_base_path
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def relative_url(context: Any, path: Any) -> str:
    """``{% relative_url "/shop/" %}`` -> ``/repo/shop/`` under ``site.base_path``."""
    return with_base_path(path, str(context.get("site_base_path", "") or ""))


@register.simple_tag(takes_context=True)
def absolute_url(context: Any, path: Any) -> str:
    """``{% absolute_url "/shop/" %}`` -> ``https://example.com/repo/shop/``."""
    rel = with_base_path(path, str(context.get("site_base_path", "") or ""))
    return _absolute_url(context.get("site_base_url", ""), rel)


# -- localization (Phase 1.4) ------------------------------------------------------


def _locale(context: Any) -> LocaleSettings:
    return LocaleSettings(
        language=str(context.get("site_language", "en") or "en"),
        direction=str(context.get("site_direction", "ltr") or "ltr"),
        locale=str(context.get("site_locale", "en-US") or "en-US"),
        digits=str(context.get("site_digits", "latin") or "latin"),
        calendar=str(context.get("site_calendar", "gregorian") or "gregorian"),
        currency_display=str(context.get("site_currency_display", "code") or "code"),
    )


@register.simple_tag(takes_context=True)
def format_number(context: Any, value: Any) -> str:
    """``{% format_number 1234567 %}`` -> ``1,234,567`` or ``۱٬۲۳۴٬۵۶۷`` (fa)."""
    return l10n.format_number(value, _locale(context))


@register.simple_tag(takes_context=True)
def format_money(context: Any, value: Any, currency: Any = "") -> str:
    """``{% format_money 3290000 "IRR" %}`` -> ``۳٬۲۹۰٬۰۰۰ ریال`` on a fa site."""
    return l10n.format_money(value, currency, _locale(context))


@register.simple_tag(takes_context=True)
def format_date(context: Any, value: Any, calendar: str = "") -> str:
    """``{% format_date page_date %}`` in the site's calendar (Jalali for fa)."""
    return l10n.format_date(value, _locale(context), calendar=calendar or None)


@register.simple_tag(takes_context=True)
def localize_digits(context: Any, value: Any) -> str:
    """Show the digits of ``value`` in the site's digit style."""
    return l10n.localize_digits(value, _locale(context).digits)


@register.filter
def persian_digits(value: Any) -> str:
    """``{{ "2026"|persian_digits }}`` -> ``۲۰۲۶``."""
    return l10n.to_persian_digits(value)


@register.filter
def latin_digits(value: Any) -> str:
    return l10n.to_latin_digits(value)


@register.filter
def jalali(value: Any, language: str = "fa") -> str:
    """``{{ page_date|jalali }}`` -> ``۱۲ آذر ۱۴۰۵``; ``|jalali:"en"`` -> ``12 Azar 1405``."""
    settings = LocaleSettings(
        language=language, digits="persian" if language == "fa" else "latin"
    )
    return l10n.format_date(value, settings, calendar="jalali")


@register.filter
def iso_date(value: Any) -> str:
    """``YYYY-MM-DD`` for ``<time datetime="...">``."""
    return l10n.iso_date(value)


# -- string translation (Phase 1.10) -----------------------------------------------


@register.simple_tag(takes_context=True)
def t(context: Any, key: Any, **params: Any) -> str:
    """``{% t "commerce.buy_now" %}`` -> ``خرید`` on a Persian site.

    Keyword arguments fill ``{name}`` placeholders; numbers are shown in the
    site's digits: ``{% t "grid.item" number=forloop.counter %}``. Use
    ``{% t "key" as label %}`` to store the text in a variable.
    """
    translator = context.get("wg_translator")
    if translator is None:
        translator = build_translator(str(context.get("site_language", "en") or "en"), [])
    digits = str(context.get("site_digits", "latin") or "latin")
    localized = {
        name: l10n.localize_digits(value, digits)
        if isinstance(value, int) or (isinstance(value, str) and value.isdigit())
        else value
        for name, value in params.items()
    }
    return str(translator.gettext(str(key), **localized))
