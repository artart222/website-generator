"""Phase 1.4: RTL/Persian - lang/dir from config, Unicode slugs, Jalali, digits, Toman."""

from __future__ import annotations

from datetime import UTC, date

import pytest
from core import l10n
from core.config import Config
from core.frontend_manager import islands_settings
from core.l10n import LocaleSettings, locale_settings_from_config, make_slug
from core.starters import scaffold_starter
from utils.fs_manager import FileSystemManager

from tests.site_factory import REPO_ROOT, THEMES_ROOT, build_site, make_site, page, read

FA = LocaleSettings("fa", "rtl", "fa-IR", "persian", "jalali", "rial")
TOMAN = LocaleSettings("fa", "rtl", "fa-IR", "persian", "jalali", "toman")
EN = LocaleSettings()

THEMES = sorted(p.name for p in THEMES_ROOT.iterdir() if (p / "theme.yaml").exists())


# -- slugs ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("سلام دنیا", "سلام-دنیا"),
        ("می‌خواهم بخرم", "میخواهم-بخرم"),  # ZWNJ removed
        ("كتاب علي", "کتاب-علی"),  # Arabic yeh/kaf -> Persian
        ("قیمت ۱۴۰۳", "قیمت-1403"),  # Persian digits -> Latin
        ("Hello World", "hello-world"),
        ("Café déjà vu", "cafe-deja-vu"),  # Latin text keeps the old ASCII slugs
        ("Salam دنیا", "salam-دنیا"),
    ],
)
def test_make_slug_keeps_persian_readable(title, expected):
    assert make_slug(title) == expected


def test_make_slug_styles():
    assert make_slug("سلام دنیا", "ascii") == "slm-dny"
    assert make_slug("Café", "unicode") == "café"
    assert make_slug(make_slug("سلام دنیا")) == "سلام-دنیا"  # idempotent


# -- digits, numbers, money, dates ---------------------------------------------


def test_digits_round_trip():
    assert l10n.to_persian_digits("2026-12-03") == "۲۰۲۶-۱۲-۰۳"
    assert l10n.to_latin_digits("۱۴۰۵/۰۹/۱۲ و ١٢٣") == "1405/09/12 و 123"


def test_format_number():
    assert l10n.format_number(1234567, EN) == "1,234,567"
    assert l10n.format_number(1234567, FA) == "۱٬۲۳۴٬۵۶۷"
    assert l10n.format_number("12.5", FA) == "۱۲٫۵۰"
    assert l10n.format_number("n/a", FA) == "n/a"


def test_format_money_shows_irr_as_rial_on_persian_sites():
    assert l10n.format_money(3290000, "IRR", FA) == "۳٬۲۹۰٬۰۰۰ ریال"
    assert l10n.format_money(329000, "IRT", FA) == "۳٬۲۹۰٬۰۰۰ ریال"  # IRT stored as Toman
    assert l10n.format_money(3290000, "IRR", EN) == "IRR 3,290,000"
    assert l10n.format_money(3290000, "IRR", TOMAN) == "۳۲۹٬۰۰۰ تومان"  # opt-in
    assert l10n.format_money(329000, "IRT", TOMAN) == "۳۲۹٬۰۰۰ تومان"
    assert l10n.format_money(12, "USD", FA) == "۱۲ USD"
    assert l10n.format_money(None, "IRR", FA) == ""


@pytest.mark.parametrize(
    ("gregorian", "jalali"),
    [
        ((2024, 3, 20), (1403, 1, 1)),  # Nowruz 1403
        ((2025, 3, 21), (1404, 1, 1)),
        ((2026, 12, 3), (1405, 9, 12)),
        ((2000, 1, 1), (1378, 10, 11)),
        ((2025, 3, 20), (1403, 12, 30)),  # 1403 is a leap year
    ],
)
def test_gregorian_to_jalali(gregorian, jalali):
    assert l10n.gregorian_to_jalali(*gregorian) == jalali


def test_format_date():
    assert l10n.format_date("2026-12-03", FA) == "۱۲ آذر ۱۴۰۵"
    assert l10n.format_date(date(2026, 12, 3), EN) == "3 December 2026"
    assert l10n.format_date("2026-12-03", EN, calendar="jalali") == "12 Azar 1405"
    assert l10n.format_date("2026-12-03 14:05:30", FA) == "۱۲ آذر ۱۴۰۵، ۱۴:۰۵:۳۰"
    assert l10n.format_date("2026-12-03T14:05:30", EN) == "3 December 2026, 14:05:30"
    assert l10n.format_date("not a date", FA) == "not a date"
    assert l10n.iso_date("2026-12-03") == "2026-12-03"
    assert l10n.iso_date("2026-12-03T10:00:00") == "2026-12-03T10:00:00"
    assert l10n.iso_date("2026-12-03T14:05:30+03:30") == "2026-12-03T10:35:30Z"
    assert l10n.sitemap_lastmod("2026-12-03") == "2026-12-03"
    assert l10n.sitemap_lastmod("2026-12-03 14:05:30") == "2026-12-03T14:05:30Z"
    assert l10n.sitemap_lastmod("2026-12-03T14:05:30+03:30") == "2026-12-03T10:35:30Z"


# -- config --------------------------------------------------------------------


def _config(site: dict) -> Config:
    config = Config()
    config.settings["site"].update(site)
    return config



def test_parse_datetime_accepts_space_iso_and_offsets():
    from datetime import datetime, timedelta, timezone

    assert l10n.parse_datetime("2026-12-03") == datetime(2026, 12, 3, 0, 0, 0)
    assert l10n.parse_datetime("2026-12-03 14:05:30") == datetime(2026, 12, 3, 14, 5, 30)
    assert l10n.parse_datetime("2026-12-03T14:05:30") == datetime(2026, 12, 3, 14, 5, 30)
    assert l10n.parse_datetime("۲۰۲۶-۱۲-۰۳ ۱۴:۰۵:۳۰") == datetime(2026, 12, 3, 14, 5, 30)
    zulu = l10n.parse_datetime("2026-12-03T14:05:30Z")
    assert zulu == datetime(2026, 12, 3, 14, 5, 30, tzinfo=UTC)
    tehran = l10n.parse_datetime("2026-12-03T14:05:30+03:30")
    assert tehran == datetime(2026, 12, 3, 14, 5, 30, tzinfo=timezone(timedelta(hours=3, minutes=30)))
    assert l10n.to_utc(tehran) == datetime(2026, 12, 3, 10, 35, 30, tzinfo=UTC)
    assert l10n.parse_datetime("not a date") is None
    assert l10n.is_date_only("2026-12-03") is True
    assert l10n.is_date_only("2026-12-03 00:00:00") is False


def test_locale_settings_auto_values():
    fa = locale_settings_from_config(_config({"language": "fa"}))
    assert (fa.direction, fa.locale, fa.digits, fa.calendar, fa.currency_display) == (
        "rtl",
        "fa-IR",
        "persian",
        "jalali",
        "rial",
    )
    en = locale_settings_from_config(_config({}))
    assert (en.language, en.direction, en.locale, en.digits, en.calendar) == (
        "en",
        "ltr",
        "en-US",
        "latin",
        "gregorian",
    )
    custom = locale_settings_from_config(
        _config({"language": "fa", "digits": "latin", "calendar": "gregorian", "locale": "fa-AF"})
    )
    assert (custom.digits, custom.calendar, custom.locale) == ("latin", "gregorian", "fa-AF")


def test_islands_settings_replace_hard_coded_en_us():
    settings = islands_settings(_config({"language": "fa"}))
    assert settings["numberLocale"] == "fa-IR-u-nu-arabext"
    assert settings["currencyDisplay"] == "rial"
    assert settings["currencyLabels"]["rial"] == "ریال"
    assert settings["direction"] == "rtl"
    assert islands_settings(_config({}))["numberLocale"] == "en-US-u-nu-latn"


def test_islands_script_has_no_hard_coded_locale():
    source = (REPO_ROOT / "packages/wg-core/core/frontend_manager.py").read_text(encoding="utf-8")
    assert "NumberFormat('en-US'" not in source


# -- end to end ----------------------------------------------------------------


FA_FILES = {
    "source/pages/index.md": page("خانه", "خوش آمدید.", type="index"),
    "source/pages/about.md": page("درباره ما", "درباره ما."),
    "source/blog/first-post.md": page("سلام دنیا", "اولین نوشته.", date="2026-12-03"),
}


@pytest.mark.parametrize("theme", THEMES)
def test_persian_site_is_rtl_with_readable_slugs_and_jalali_dates(tmp_path, monkeypatch, theme):
    root = make_site(
        tmp_path / "site",
        {"site": {"language": "fa"}, "theme": {"name": theme}},
        FA_FILES,
        with_default_files=False,
    )
    monkeypatch.chdir(root)
    build_site(root)

    post = read(root, "output/blog/سلام-دنیا/index.html")
    assert '<html lang="fa" dir="rtl">' in post
    assert '<time datetime="2026-12-03">۱۲ آذر ۱۴۰۵</time>' in post
    assert not (root / "output/blog/slm-dny").exists()
    assert '<html lang="fa" dir="rtl">' in read(root, "output/index.html")


def test_english_site_keeps_ltr(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/blog/first-post/index.html")
    assert '<html lang="en" dir="ltr">' in html
    assert '<time datetime="2026-01-02">2 January 2026</time>' in html


def test_template_tags_and_filters(tmp_path, monkeypatch):
    from engines.django_engine import DjangoTemplateEngine

    (tmp_path / "t.html").write_text(
        "{% format_money 3290000 'IRR' %}|{% format_number 1500 %}|{% format_date d %}|"
        "{{ '2026'|persian_digits }}|{{ d|jalali }}|{{ d|jalali:'en' }}|{{ d|iso_date }}",
        encoding="utf-8",
    )
    engine = DjangoTemplateEngine([str(tmp_path)])
    context = {**FA.as_context(), "d": "2026-12-03"}
    assert engine.render("t.html", context) == (
        "۳٬۲۹۰٬۰۰۰ ریال|۱٬۵۰۰|۱۲ آذر ۱۴۰۵|۲۰۲۶|۱۲ آذر ۱۴۰۵|12 Azar 1405|2026-12-03"
    )


def test_theme_css_uses_logical_properties():
    import re

    physical = re.compile(
        r"(margin|padding|border)-(left|right)\s*:|^\s*(left|right)\s*:|"
        r"text-align:\s*(left|right)|float:\s*(left|right)",
        re.MULTILINE,
    )
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path in THEMES_ROOT.rglob("*.css")
        if physical.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_init_language_sets_site_language(tmp_path):
    scaffold_starter(tmp_path, "blog", FileSystemManager(), language="fa")
    config = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "site:\n  language: fa\n" in config



def test_digits_money_and_dates_are_shared_with_the_runtime_and_studio():
    """core.l10n re-exports wg_contracts.l10n, which the runtime (no wg-core) can use."""
    import core.l10n
    import wg_contracts.l10n

    for name in ("LocaleSettings", "format_money", "format_date", "format_number", "gregorian_to_jalali"):
        assert getattr(core.l10n, name) is getattr(wg_contracts.l10n, name)
    fa = wg_contracts.l10n.LocaleSettings(
        language="fa", direction="rtl", locale="fa-IR", digits="persian", calendar="jalali", currency_display="rial"
    )
    assert wg_contracts.l10n.format_money("3290000", "IRR", fa) == "۳٬۲۹۰٬۰۰۰ ریال"
    assert wg_contracts.l10n.format_date("2026-03-21", fa) == "۱ فروردین ۱۴۰۵"
    source = (REPO_ROOT / "packages/wg-contracts/wg_contracts/l10n.py").read_text(encoding="utf-8")
    assert "import slugify" not in source and "from core" not in source
