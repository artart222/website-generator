"""Engine-neutral template helpers.

Every template engine exposes the same helpers to themes: URL helpers that
respect ``site.base_path``, locale-aware number/money/date formatting, digit
conversion and string translation. The logic lives here, with no template
engine imported; each engine adapter only *registers* these functions in its
own syntax:

* Django (:mod:`engines.wg_template_tags`): ``{% t "key" %}``,
  ``{{ value|jalali }}``.
* Jinja (:mod:`engines.jinja_engine`): ``{{ t("key") }}``,
  ``{{ value|jalali }}``.

Context helpers take the template context (any mapping) as their first
argument.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from core import l10n
from core.i18n import build_translator
from core.l10n import LocaleSettings
from core.urls import absolute_url as _absolute_url
from core.urls import with_base_path


def locale_from_context(context: Mapping[str, Any]) -> LocaleSettings:
    return LocaleSettings(
        language=str(context.get("site_language", "en") or "en"),
        direction=str(context.get("site_direction", "ltr") or "ltr"),
        locale=str(context.get("site_locale", "en-US") or "en-US"),
        digits=str(context.get("site_digits", "latin") or "latin"),
        calendar=str(context.get("site_calendar", "gregorian") or "gregorian"),
        currency_display=str(context.get("site_currency_display", "code") or "code"),
    )


# -- context helpers ---------------------------------------------------------------


def relative_url(context: Mapping[str, Any], path: Any) -> str:
    """``/shop/`` -> ``/repo/shop/`` under ``site.base_path``."""
    return with_base_path(path, str(context.get("site_base_path", "") or ""))


def absolute_url(context: Mapping[str, Any], path: Any) -> str:
    """``/shop/`` -> ``https://example.com/repo/shop/``."""
    rel = with_base_path(path, str(context.get("site_base_path", "") or ""))
    return _absolute_url(context.get("site_base_url", ""), rel)


def format_number(context: Mapping[str, Any], value: Any) -> str:
    return l10n.format_number(value, locale_from_context(context))


def format_money(context: Mapping[str, Any], value: Any, currency: Any = "") -> str:
    return l10n.format_money(value, currency, locale_from_context(context))


def format_date(context: Mapping[str, Any], value: Any, calendar: str = "") -> str:
    return l10n.format_date(value, locale_from_context(context), calendar=calendar or None)


def localize_digits(context: Mapping[str, Any], value: Any) -> str:
    return l10n.localize_digits(value, locale_from_context(context).digits)


def translate(context: Mapping[str, Any], key: Any, **params: Any) -> str:
    """Translate ``key`` with the site's catalog; numbers use the site's digits."""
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


# -- filters -----------------------------------------------------------------------


def persian_digits(value: Any) -> str:
    return l10n.to_persian_digits(value)


def latin_digits(value: Any) -> str:
    return l10n.to_latin_digits(value)


def jalali(value: Any, language: str = "fa") -> str:
    settings = LocaleSettings(
        language=language, digits="persian" if language == "fa" else "latin"
    )
    return l10n.format_date(value, settings, calendar="jalali")


def iso_date(value: Any) -> str:
    return l10n.iso_date(value)


#: Helpers that read the template context; engines bind them per render.
CONTEXT_HELPERS: dict[str, Callable[..., str]] = {
    "relative_url": relative_url,
    "absolute_url": absolute_url,
    "format_number": format_number,
    "format_money": format_money,
    "format_date": format_date,
    "localize_digits": localize_digits,
    "t": translate,
}

#: Plain value filters.
FILTERS: dict[str, Callable[..., str]] = {
    "persian_digits": persian_digits,
    "latin_digits": latin_digits,
    "jalali": jalali,
    "iso_date": iso_date,
}
