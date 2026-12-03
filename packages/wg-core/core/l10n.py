"""Localization helpers: language/direction, Unicode slugs, digits, money, dates.

The site's language settings live under ``site``::

    site:
      language: fa          # BCP 47 language of the content (html lang)
      direction: auto       # auto | rtl | ltr  (auto: rtl for fa, ar, he, ...)
      locale: auto          # auto | fa-IR | en-US ... (number/date formatting)
      digits: auto          # auto | persian | latin  (auto: persian for fa)
      calendar: auto        # auto | jalali | gregorian (auto: jalali for fa)
      currency_display: auto  # auto | toman | rial | code (auto: toman for fa)

Everything here is pure Python with no extra dependency (the Jalali
conversion is the standard arithmetic algorithm), so it works offline on an
Iranian VPS.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from slugify import slugify as _slugify

RTL_LANGUAGES = {"ar", "fa", "he", "iw", "ps", "ur", "ckb", "ku", "sd", "ug", "yi", "dv"}
DEFAULT_LOCALES = {"fa": "fa-IR", "en": "en-US", "ar": "ar", "de": "de-DE", "fr": "fr-FR"}

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
LATIN_DIGITS = "0123456789"
_TO_PERSIAN = str.maketrans(LATIN_DIGITS + ARABIC_INDIC_DIGITS, PERSIAN_DIGITS * 2)
_TO_LATIN = str.maketrans(PERSIAN_DIGITS + ARABIC_INDIC_DIGITS, LATIN_DIGITS * 2)

PERSIAN_THOUSANDS_SEPARATOR = "\u066c"  # ٬ ARABIC THOUSANDS SEPARATOR
PERSIAN_DECIMAL_SEPARATOR = "\u066b"  # ٫ ARABIC DECIMAL SEPARATOR

JALALI_MONTHS_FA = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]
JALALI_MONTHS_EN = [
    "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
    "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand",
]
GREGORIAN_MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
GREGORIAN_MONTHS_FA = [
    "ژانویه", "فوریه", "مارس", "آوریل", "مه", "ژوئن",
    "ژوئیه", "اوت", "سپتامبر", "اکتبر", "نوامبر", "دسامبر",
]

CURRENCY_LABELS = {
    "toman": {"fa": "تومان", "en": "Toman"},
    "rial": {"fa": "ریال", "en": "Rial"},
}


# -- settings ------------------------------------------------------------------


@dataclass(frozen=True)
class LocaleSettings:
    language: str = "en"
    direction: str = "ltr"
    locale: str = "en-US"
    digits: str = "latin"
    calendar: str = "gregorian"
    currency_display: str = "code"

    @property
    def is_rtl(self) -> bool:
        return self.direction == "rtl"

    def as_context(self) -> dict[str, Any]:
        return {
            "site_language": self.language,
            "site_direction": self.direction,
            "site_locale": self.locale,
            "site_digits": self.digits,
            "site_calendar": self.calendar,
            "site_currency_display": self.currency_display,
        }


def primary_language(language: str) -> str:
    return str(language or "en").replace("_", "-").split("-")[0].lower() or "en"


def locale_settings_from_config(config: Any) -> LocaleSettings:
    """Resolve ``site.language`` and friends, filling ``auto`` values."""
    language = str(config.get("site.language", "en") or "en").strip() or "en"
    primary = primary_language(language)
    is_fa = primary == "fa"

    def pick(key: str, auto_value: str, allowed: set[str]) -> str:
        value = str(config.get(key, "auto") or "auto").strip().lower()
        if value == "auto" or value not in allowed:
            return auto_value
        return value

    direction = pick("site.direction", "rtl" if primary in RTL_LANGUAGES else "ltr", {"rtl", "ltr"})
    locale_value = str(config.get("site.locale", "auto") or "auto").strip()
    if locale_value.lower() == "auto":
        locale_value = DEFAULT_LOCALES.get(primary, language)
    digits = pick("site.digits", "persian" if is_fa else "latin", {"persian", "latin"})
    calendar = pick("site.calendar", "jalali" if is_fa else "gregorian", {"jalali", "gregorian"})
    currency_display = pick(
        "site.currency_display", "toman" if is_fa else "code", {"toman", "rial", "code"}
    )
    return LocaleSettings(
        language=language,
        direction=direction,
        locale=locale_value,
        digits=digits,
        calendar=calendar,
        currency_display=currency_display,
    )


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


# -- digits and numbers --------------------------------------------------------


def to_persian_digits(value: Any) -> str:
    return str(value).translate(_TO_PERSIAN)


def to_latin_digits(value: Any) -> str:
    return str(value).translate(_TO_LATIN)


def localize_digits(value: Any, digits: str) -> str:
    return to_persian_digits(value) if digits == "persian" else str(value)


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return Decimal(to_latin_digits(str(value)).replace(",", "").replace("٬", "").strip())
    except (InvalidOperation, ValueError):
        return None


def format_number(value: Any, settings: LocaleSettings, *, decimals: int | None = None) -> str:
    """Group thousands and localize digits; non-numbers are returned as-is."""
    number = _to_decimal(value)
    if number is None:
        return "" if value is None else str(value)
    if decimals is None:
        decimals = 0 if number == number.to_integral_value() else 2
    text = f"{number:,.{decimals}f}"
    if settings.digits == "persian":
        text = (
            text.replace(",", "\x00")
            .replace(".", PERSIAN_DECIMAL_SEPARATOR)
            .replace("\x00", PERSIAN_THOUSANDS_SEPARATOR)
        )
        return to_persian_digits(text)
    return text


def format_money(value: Any, currency: Any, settings: LocaleSettings) -> str:
    """Format an amount for display.

    Amounts are stored in the currency's unit (``IRR`` = rial, as the runtime
    stores them). With ``currency_display: toman`` an ``IRR`` amount is shown
    in Toman (divided by 10, the everyday unit in Iran); ``IRT`` amounts are
    already Toman.
    """
    number = _to_decimal(value)
    code = str(currency or "").strip().upper()
    if number is None:
        return "" if value in (None, "") else str(value)

    language = primary_language(settings.language)
    label_language = "fa" if language == "fa" else "en"
    display = settings.currency_display
    if code in {"IRR", "IRT"} and display in {"toman", "rial"}:
        if code == "IRR" and display == "toman":
            number = number / 10
        elif code == "IRT" and display == "rial":
            number = number * 10
        amount = format_number(number, settings)
        label = CURRENCY_LABELS[display][label_language]
        return f"{amount} {label}"

    amount = format_number(number, settings)
    if not code:
        return amount
    return f"{amount} {code}" if settings.is_rtl else f"{code} {amount}"


# -- dates and the Jalali calendar ---------------------------------------------


def gregorian_to_jalali(year: int, month: int, day: int) -> tuple[int, int, int]:
    """Convert a Gregorian date to the Jalali (Solar Hijri) calendar."""
    g_days_in_month = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = year + 1 if month > 2 else year
    days = (
        355666
        + 365 * year
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + day
        + g_days_in_month[month - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = to_latin_digits(str(value or "")).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def format_date(value: Any, settings: LocaleSettings, *, calendar: str | None = None) -> str:
    """Format a date as ``day month year`` in the site's calendar and digits.

    Unparseable values are returned unchanged.
    """
    parsed = parse_date(value)
    if parsed is None:
        return "" if value is None else str(value)
    calendar = calendar or settings.calendar
    language = "fa" if primary_language(settings.language) == "fa" else "en"
    if calendar == "jalali":
        year, month, day = gregorian_to_jalali(parsed.year, parsed.month, parsed.day)
        months = JALALI_MONTHS_FA if language == "fa" else JALALI_MONTHS_EN
    else:
        year, month, day = parsed.year, parsed.month, parsed.day
        months = GREGORIAN_MONTHS_FA if language == "fa" else GREGORIAN_MONTHS_EN
    text = f"{day} {months[month - 1]} {year}"
    return localize_digits(text, settings.digits)


def iso_date(value: Any) -> str:
    """``YYYY-MM-DD`` for ``<time datetime>``, or ``""``."""
    parsed = parse_date(value)
    return parsed.isoformat() if parsed else ""
