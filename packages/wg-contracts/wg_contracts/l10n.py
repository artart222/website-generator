"""Localization helpers: language/direction, digits, money, dates.

The site's language settings live under ``site``::

    site:
      language: fa          # BCP 47 language of the content (html lang)
      direction: auto       # auto | rtl | ltr  (auto: rtl for fa, ar, he, ...)
      locale: auto          # auto | fa-IR | en-US ... (number/date formatting)
      digits: auto          # auto | persian | latin  (auto: persian for fa)
      calendar: auto        # auto | jalali | gregorian (auto: jalali for fa)
      currency_display: auto  # auto | rial | toman | code (auto: rial for fa)

Everything here is pure Python with no extra dependency (the Jalali
conversion is the standard arithmetic algorithm), so it works offline on an
Iranian VPS. It lives in ``wg-contracts`` so the generator (``core.l10n``
re-exports it), the order runtime (e-mails) and the studio format rial,
Persian digits and Jalali dates the same way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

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
        "site.currency_display", "rial" if is_fa else "code", {"toman", "rial", "code"}
    )
    return LocaleSettings(
        language=language,
        direction=direction,
        locale=locale_value,
        digits=digits,
        calendar=calendar,
        currency_display=currency_display,
    )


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
    stores them). On a Persian site the default display is rial
    (``۳٬۲۹۰٬۰۰۰ ریال``). ``currency_display: toman`` is an explicit opt-in
    that shows an ``IRR`` amount in Toman (divided by 10). ``IRT`` amounts
    are already Toman and are converted the other way when rial is shown.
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



def jalali_to_gregorian(year: int, month: int, day: int) -> tuple[int, int, int]:
    """Convert a Jalali date to Gregorian; ``ValueError`` for a date that does not exist."""
    if not (1 <= month <= 12 and 1 <= day <= (31 if month <= 6 else 30)):
        raise ValueError(f"Not a Jalali date: {year}-{month}-{day}")
    jy = year + 1595
    days = (
        -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + day
        + ((month - 1) * 31 if month < 7 else (month - 7) * 30 + 186)
    )
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = gy % 4 == 0 and (gy % 100 != 0 or gy % 400 == 0)
    month_days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 1
    for length in month_days:
        if gd <= length:
            break
        gd -= length
        gm += 1
    if gregorian_to_jalali(gy, gm, gd) != (year, month, day):
        raise ValueError(f"Not a Jalali date: {year}-{month}-{day}")
    return gy, gm, gd

def parse_datetime(value: Any) -> datetime | None:
    """Parse a date or datetime from page front matter.

    Accepts ``datetime`` and ``date`` objects (what unquoted YAML becomes),
    ``YYYY-MM-DD`` (treated as 00:00:00 with no timezone),
    ``YYYY-MM-DD HH:MM[:SS][.ffffff]``, and ISO 8601 with a ``T`` separator
    and an optional timezone (``Z``, ``+03:30``, ``-0400``). Persian and
    Arabic digits are accepted. Values without a timezone are naive; they
    are compared as UTC so listing order does not depend on the machine.
    """
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time())
    text = to_latin_digits(str(value or "")).strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def parse_date(value: Any) -> date | None:
    """The calendar date of ``value``, or ``None`` if it cannot be parsed."""
    parsed = parse_datetime(value)
    return parsed.date() if parsed else None


def is_date_only(value: Any) -> bool:
    """True when ``value`` is a calendar date with no time of day."""
    if isinstance(value, datetime):
        return False
    if isinstance(value, date):
        return True
    text = to_latin_digits(str(value or "")).strip()
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", text))


def to_utc(value: datetime) -> datetime:
    """Attach UTC to a naive datetime, or convert an aware one to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def format_date(value: Any, settings: LocaleSettings, *, calendar: str | None = None) -> str:
    """Format a date as ``day month year`` in the site's calendar and digits.

    When the value includes a time of day it is appended (``۱۴:۰۵:۳۰`` /
    ``14:05:30``), using the authored clock time. Date-only values stay a
    date with no time. Unparseable values are returned unchanged.
    """
    parsed = parse_datetime(value)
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
    if not is_date_only(value):
        clock = parsed.strftime("%H:%M:%S")
        text = f"{text}، {clock}" if language == "fa" else f"{text}, {clock}"
    return localize_digits(text, settings.digits)


def iso_date(value: Any) -> str:
    """A W3C datetime for ``<time datetime>``: ``YYYY-MM-DD``, or with time."""
    parsed = parse_datetime(value)
    if parsed is None:
        return ""
    if is_date_only(value):
        return parsed.date().isoformat()
    if parsed.tzinfo is not None:
        parsed = to_utc(parsed)
        return parsed.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    return parsed.replace(microsecond=0).isoformat(timespec="seconds")


def sitemap_lastmod(value: Any) -> str:
    """``YYYY-MM-DD`` or ``YYYY-MM-DDTHH:MM:SSZ`` for sitemap ``<lastmod>``.

    Date-only values stay a date. Datetimes are written in UTC with a ``Z``
    (naive values are treated as UTC) so the file does not depend on the
    build machine's timezone.
    """
    parsed = parse_datetime(value)
    if parsed is None:
        return ""
    if is_date_only(value):
        return parsed.date().isoformat()
    return to_utc(parsed).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
