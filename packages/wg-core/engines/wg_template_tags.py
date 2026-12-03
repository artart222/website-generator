"""Django registration of the theme helpers.

Registered as a Django template *builtin* by :class:`DjangoTemplateEngine`, so
themes use them without ``{% load %}``. The logic lives in the engine-neutral
:mod:`engines.helpers`; this module only adapts it to Django's tag syntax.
"""

from __future__ import annotations

from typing import Any

from django import template

from . import helpers

register = template.Library()


@register.simple_tag(takes_context=True)
def relative_url(context: Any, path: Any) -> str:
    """``{% relative_url "/shop/" %}`` -> ``/repo/shop/`` under ``site.base_path``."""
    return helpers.relative_url(context, path)


@register.simple_tag(takes_context=True)
def absolute_url(context: Any, path: Any) -> str:
    """``{% absolute_url "/shop/" %}`` -> ``https://example.com/repo/shop/``."""
    return helpers.absolute_url(context, path)


@register.simple_tag(takes_context=True)
def format_number(context: Any, value: Any) -> str:
    """``{% format_number 1234567 %}`` -> ``1,234,567`` or ``۱٬۲۳۴٬۵۶۷`` (fa)."""
    return helpers.format_number(context, value)


@register.simple_tag(takes_context=True)
def format_money(context: Any, value: Any, currency: Any = "") -> str:
    """``{% format_money 3290000 "IRR" %}`` -> ``۳٬۲۹۰٬۰۰۰ ریال`` on a fa site."""
    return helpers.format_money(context, value, currency)


@register.simple_tag(takes_context=True)
def format_date(context: Any, value: Any, calendar: str = "") -> str:
    """``{% format_date page_date %}`` in the site's calendar (Jalali for fa)."""
    return helpers.format_date(context, value, calendar)


@register.simple_tag(takes_context=True)
def localize_digits(context: Any, value: Any) -> str:
    """Show the digits of ``value`` in the site's digit style."""
    return helpers.localize_digits(context, value)


@register.filter
def persian_digits(value: Any) -> str:
    """``{{ "2026"|persian_digits }}`` -> ``۲۰۲۶``."""
    return helpers.persian_digits(value)


@register.filter
def latin_digits(value: Any) -> str:
    return helpers.latin_digits(value)


@register.filter
def jalali(value: Any, language: str = "fa") -> str:
    """``{{ page_date|jalali }}`` -> ``۱۲ آذر ۱۴۰۵``; ``|jalali:"en"`` -> ``12 Azar 1405``."""
    return helpers.jalali(value, language)


@register.filter
def iso_date(value: Any) -> str:
    """``YYYY-MM-DD`` for ``<time datetime="...">``."""
    return helpers.iso_date(value)


@register.simple_tag(takes_context=True)
def t(context: Any, key: Any, **params: Any) -> str:
    """``{% t "commerce.buy_now" %}`` -> ``خرید`` on a Persian site.

    Keyword arguments fill ``{name}`` placeholders; numbers are shown in the
    site's digits: ``{% t "grid.item" number=forloop.counter %}``. Use
    ``{% t "key" as label %}`` to store the text in a variable.
    """
    return helpers.translate(context, key, **params)
