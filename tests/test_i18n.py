"""Phase 1.10: string translation - fa/en catalogs for themes, wg and the runtime."""

from __future__ import annotations

import json
import re
import subprocess
import sys

import pytest
from core.config import Config
from core.frontend_manager import islands_settings
from core.i18n import CORE_LOCALES_DIR, build_translator, language_chain
from django.conf import settings as django_settings
from django.utils import translation

from tests.site_factory import (
    REPO_ROOT,
    THEMES_ROOT,
    base_config,
    build_site,
    make_site,
    page,
    read,
)

THEMES_DIR = THEMES_ROOT
THEMES = sorted(p.name for p in THEMES_DIR.iterdir() if (p / "theme.yaml").exists())
LANGUAGES = ("en", "fa")
T_TAG = re.compile(r'\{%\s*t\s+"([^"]+)"')


def _catalog(directory, language):
    return json.loads((directory / f"{language}.json").read_text(encoding="utf-8"))


def _keys(directory, language):
    return {key for key in _catalog(directory, language) if not key.startswith("_")}


# -- translator ------------------------------------------------------------------


def test_language_chain():
    assert language_chain("fa-IR") == ["fa-IR", "fa", "en"]
    assert language_chain("en") == ["en"]


def test_translator_lookup_fallback_and_placeholders(tmp_path):
    (tmp_path / "fa.json").write_text(
        json.dumps({"hello": "سلام {name}", "only.fa": "فقط"}), encoding="utf-8"
    )
    (tmp_path / "en.json").write_text(
        json.dumps({"hello": "Hello {name}", "only.en": "English only"}), encoding="utf-8"
    )
    fa = build_translator("fa-IR", [tmp_path])
    assert fa("hello", name="آرتین") == "سلام آرتین"
    assert fa("only.en") == "English only"  # falls back to English
    assert fa("missing.key") == "missing.key"  # visible, never crashes
    assert fa("hello") == "سلام {name}"  # unknown placeholders stay
    assert fa("commerce.buy_now") == "خرید"  # core catalog


def test_priority_core_then_dirs_then_overrides(tmp_path):
    (tmp_path / "fa.json").write_text(json.dumps({"commerce.buy_now": "بخر"}), encoding="utf-8")
    assert build_translator("fa", [tmp_path])("commerce.buy_now") == "بخر"
    translator = build_translator("fa", [tmp_path], {"fa": {"commerce.buy_now": "سفارش"}})
    assert translator("commerce.buy_now") == "سفارش"


# -- catalogs ------------------------------------------------------------------


@pytest.mark.parametrize("directory", [CORE_LOCALES_DIR, *[THEMES_DIR / t / "locales" for t in THEMES]])
def test_fa_and_en_catalogs_have_the_same_keys(directory):
    assert _keys(directory, "fa") == _keys(directory, "en")


@pytest.mark.parametrize("theme", THEMES)
def test_every_theme_key_is_translated(theme):
    available = {
        lang: _keys(CORE_LOCALES_DIR, lang) | _keys(THEMES_DIR / theme / "locales", lang)
        for lang in LANGUAGES
    }
    used = {
        key
        for template in (THEMES_DIR / theme).rglob("*.html")
        for key in T_TAG.findall(template.read_text(encoding="utf-8"))
    }
    assert used, "theme uses no translated strings"
    for lang in LANGUAGES:
        assert used - available[lang] == set(), lang


@pytest.mark.parametrize("theme", THEMES)
def test_theme_templates_have_no_hard_coded_ui_text(theme):
    allowed = {"wg"}
    offenders = []
    for template in (THEMES_DIR / theme).rglob("*.html"):
        source = re.sub(r"\{[{%#].*?[%}#]\}", "", template.read_text(encoding="utf-8"), flags=re.DOTALL)
        source = re.sub(r"<(script|style)\b.*?</\1>", "", source, flags=re.DOTALL)
        for text in re.findall(r">([^<>]+)<", source):
            words = " ".join(text.split())
            if re.search(r"[A-Za-z]{2,}", words) and words not in allowed:
                offenders.append(f"{template.name}: {words}")
        for attr, value in re.findall(r'\b(aria-label|placeholder|title|alt)="([^"]*)"', source):
            if re.search(r"[A-Za-z]{2,}", value):
                offenders.append(f"{template.name}: {attr}={value}")
    assert offenders == []


# -- builds ----------------------------------------------------------------------


@pytest.mark.parametrize("theme", THEMES)
def test_persian_site_uses_persian_ui_strings(tmp_path, monkeypatch, theme):
    root = make_site(
        tmp_path / "site",
        {"site": {"language": "fa"}, "theme": {"name": theme}},
    )
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/index.html")
    assert 'aria-label="منوی اصلی"' in html
    assert "Primary navigation" not in html
    blog = read(root, "output/blog/index.html")
    assert "مشاهدهٔ جزئیات" in blog and "View details" not in blog


def test_english_site_keeps_english_strings(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    build_site(root)
    assert 'aria-label="Primary navigation"' in read(root, "output/index.html")
    assert "View details" in read(root, "output/blog/index.html")


def test_site_can_override_strings(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {
            "site": {"language": "fa", "translations": {"fa": {"nav.primary": "فهرست"}}},
            "extensions": {"enabled": ["wg-commerce", *base_config()["extensions"]["enabled"]]},
        },
        {"source/blog/tray.md": page("سینی", "", type="product", price=3290000, currency="IRR")},
    )
    (root / "locales").mkdir()
    (root / "locales" / "fa.json").write_text(
        json.dumps({"commerce.buy_now": "همین حالا بخرید"}), encoding="utf-8"
    )
    monkeypatch.chdir(root)
    build_site(root)
    assert 'aria-label="فهرست"' in read(root, "output/index.html")
    blog = read(root, "output/blog/index.html")
    assert "همین حالا بخرید" in blog
    assert "۳٬۲۹۰٬۰۰۰ ریال" in blog


# -- islands ---------------------------------------------------------------------


def test_islands_messages_come_from_catalogs():
    config = Config()
    config.settings["site"]["language"] = "fa"
    messages = islands_settings(config)["messages"]
    assert messages["cart_empty"].startswith("سبد خرید شما خالی است")
    assert messages["status_paid"] == "پرداخت‌شده"
    english = islands_settings(Config())["messages"]
    assert english["checkout_failed"] == "Checkout failed"


def test_islands_script_reads_messages_through_t():
    # The core islands script and the shop islands of wg-commerce.
    source = (REPO_ROOT / "packages/wg-core/core/frontend_manager.py").read_text(encoding="utf-8")
    source += (REPO_ROOT / "packages/wg-commerce/wg_commerce/islands/commerce.js").read_text(encoding="utf-8")
    for key in _keys(CORE_LOCALES_DIR, "en"):
        if key.startswith("islands.") and not key.startswith("islands.status_"):
            assert f"t('{key.removeprefix('islands.')}'" in source, key


# -- runtime (Django gettext groundwork) -----------------------------------------


def test_runtime_language_settings():
    assert ("fa", "فارسی") in django_settings.LANGUAGES
    assert "django.middleware.locale.LocaleMiddleware" in django_settings.MIDDLEWARE


def test_runtime_status_labels_are_translated():
    from wg_runtime.runtime.models import Order

    labels = dict(Order.STATUS_CHOICES)
    with translation.override("fa"):
        assert str(labels[Order.STATUS_PENDING_PAYMENT]) == "در انتظار پرداخت"
    with translation.override("en"):
        assert str(labels[Order.STATUS_PENDING_PAYMENT]) == "Pending Payment"


def test_compiled_runtime_messages_are_up_to_date():
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts/compile_messages.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
