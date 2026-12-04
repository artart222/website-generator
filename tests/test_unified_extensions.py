"""Phase 2.8: one plugin/extension system and engine-neutral templates."""

from __future__ import annotations

import importlib
import logging
import sys
import warnings

import pytest
from core.errors import ConfigError, PluginError
from core.hooks import HookBus, accepted_kwargs
from core.plugin_manager import is_plugin_reference, resolve_plugin_class
from engines.factory import available_template_engines, create_template_engine
from plugins.base_plugin import LifecycleEvent as LegacyLifecycleEvent
from plugins.sitemap_generator import SitemapPlugin
from wg_contracts.hooks import LifecycleEvent

from tests import support_extensions
from tests.site_factory import base_config, build_site, make_site, page, read

HOOKS = "tests.support_extensions:hook_extension"
FAILING = "tests.support_extensions:failing_extension"
ENGINE = "tests.support_extensions:engine_extension"
NARROW = "tests.support_extensions:NarrowSignaturePlugin"


@pytest.fixture(autouse=True)
def _clear_calls():
    support_extensions.CALLS.clear()
    yield
    support_extensions.CALLS.clear()


def _enabled(*names: str) -> dict:
    return {"extensions": {"enabled": [*base_config()["extensions"]["enabled"], *names]}}


def test_one_event_vocabulary():
    assert LegacyLifecycleEvent is LifecycleEvent
    assert LifecycleEvent.AFTER_JSON_EXPORT.value == "after_json_export"


def test_plugin_references_are_told_apart_from_extensions():
    assert resolve_plugin_class("SitemapPlugin") is SitemapPlugin
    assert is_plugin_reference(NARROW)
    assert not is_plugin_reference("wg-commerce")
    assert not is_plugin_reference(HOOKS)  # a factory function, not a plugin class


def test_plugins_and_extensions_share_one_list(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", _enabled(HOOKS, NARROW))
    monkeypatch.chdir(root)
    project = build_site(root)

    names = [type(p).__name__ for p in project.plugin_manager.plugins]
    # Listed plugins first, in order, then plugins the extension ships.
    assert names == [
        "CollectionIndexerPlugin",
        "SpecialPagesPlugin",
        "SitemapPlugin",
        "NarrowSignaturePlugin",
        "ShippedPlugin",
    ]
    calls = support_extensions.CALLS
    # Hooks get only the arguments they name; plugins run before extension hooks.
    assert ("plugin.after_build", ("site", "config")) in calls
    assert ("extension.after_build", ("project", "site")) in calls
    assert calls.index(("plugin.after_build", ("site", "config"))) < calls.index(
        ("extension.after_build", ("project", "site"))
    )
    shipped = next(c for c in calls if c[0] == "shipped.after_routes_built")
    assert {"site", "config", "fs_manager", "project"} <= set(shipped[1])

    html = read(root, "output/about/index.html")
    assert html.index("/from-plugin.css") < html.index("/from-extension.css")


def test_wg_sitemap_extension_brings_the_sitemap_plugin(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {"extensions": {"enabled": ["CollectionIndexerPlugin", "wg-sitemap"]}},
    )
    monkeypatch.chdir(root)
    project = build_site(root)
    assert [type(p).__name__ for p in project.plugin_manager.plugins] == [
        "CollectionIndexerPlugin",
        "SitemapPlugin",
    ]
    assert (root / "output" / "sitemap.xml").exists()


def test_legacy_plugins_key_still_works_with_a_deprecation_warning(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {"extensions": {"enabled": []}, "plugins": ["CollectionIndexerPlugin", "SitemapPlugin"]},
    )
    monkeypatch.chdir(root)
    with pytest.warns(DeprecationWarning, match="extensions.enabled"):
        project = build_site(root)
    assert [type(p).__name__ for p in project.plugin_manager.plugins] == [
        "CollectionIndexerPlugin",
        "SitemapPlugin",
    ]
    assert (root / "output" / "sitemap.xml").exists()


def test_extension_hook_errors_follow_the_build_error_policy(tmp_path, monkeypatch, caplog):
    root = make_site(tmp_path / "site", _enabled(FAILING))
    monkeypatch.chdir(root)
    with pytest.raises(PluginError, match="failed on 'after_build': boom"):
        build_site(root)

    lenient = make_site(tmp_path / "lenient", {**_enabled(FAILING), "build": {"strict": False}})
    monkeypatch.chdir(lenient)
    with caplog.at_level(logging.ERROR):
        build_site(lenient, caplog=caplog)
    assert "boom" in caplog.text
    assert (lenient / "output" / "index.html").exists()


def test_hook_bus_without_extensions():
    class Plugins:
        def run_hook_collect(self, name, **kwargs):
            return [name]

        def run_hook(self, name, **kwargs):
            return None

    bus = HookBus(Plugins(), None)
    assert bus.collect(LifecycleEvent.INJECT_JS) == ["inject_js"]
    bus.emit("after_build")


def test_accepted_kwargs_filters_by_signature():
    def narrow(site, *, page=None):
        return None

    def wide(**kwargs):
        return None

    given = {"site": 1, "page": 2, "project": 3}
    assert accepted_kwargs(narrow, given) == {"site": 1, "page": 2}
    assert accepted_kwargs(wide, given) == given


def test_old_extensions_base_import_warns():
    sys.modules.pop("extensions.base", None)
    with pytest.warns(DeprecationWarning, match="wg_contracts.extension"):
        module = importlib.import_module("extensions.base")
    from wg_contracts.extension import BaseExtension

    assert module.BaseExtension is BaseExtension


# -- template engines ----------------------------------------------------------------


def test_builtin_engines_are_listed_and_unknown_names_fail_clearly():
    assert {"django", "jinja"} <= set(available_template_engines())
    with pytest.raises(ValueError, match="Available engines: .*django"):
        create_template_engine("mako", [])


def test_jinja_engine_uses_the_same_helpers(tmp_path):
    pytest.importorskip("jinja2")
    (tmp_path / "page.html").write_text(
        '{{ t("page.return_home") }}|{{ relative_url("/shop/") }}|{{ "2026"|persian_digits }}'
        "|{{ format_money(3290000, 'IRR') }}|{{ body }}",
        encoding="utf-8",
    )
    engine = create_template_engine("jinja", [str(tmp_path)])
    from core.i18n import build_translator

    out = engine.render(
        "page.html",
        {
            "site_base_path": "/repo",
            "site_language": "fa",
            "site_digits": "persian",
            "site_locale": "fa-IR",
            "site_currency_display": "rial",
            "wg_translator": build_translator("fa", []),
            "body": "<b>x</b>",
        },
    )
    parts = out.split("|")
    assert parts[0] == build_translator("fa", []).gettext("page.return_home")
    assert parts[1] == "/repo/shop/"
    assert parts[2] == "۲۰۲۶"
    assert parts[3] == "۳٬۲۹۰٬۰۰۰ ریال"
    assert parts[4] == "&lt;b&gt;x&lt;/b&gt;"  # autoescaped like Django
    assert engine.has_template("page.html")
    assert not engine.has_template("missing.html")


JINJA_THEME = {
    "themes/jinja-mini/theme.yaml": (
        "name: jinja-mini\nversion: 1\nengine: jinja\nlayouts:\n"
        "  base: layouts/base.html\n  document: layouts/document.html\n"
        "  collection: layouts/document.html\n  not_found: layouts/document.html\n"
    ),
    "themes/jinja-mini/layouts/base.html": (
        '<html lang="{{ site_language }}"><title>{{ page_title }}</title>'
        "{% block content %}{% endblock %}</html>\n"
    ),
    "themes/jinja-mini/layouts/document.html": (
        '{% extends "layouts/base.html" %}{% block content %}'
        '<a href="{{ relative_url("/about/") }}">{{ t("page.return_home") }}</a>'
        "{{ content|safe }}{% endblock %}\n"
    ),
}


def test_full_build_with_a_jinja_theme(tmp_path, monkeypatch):
    pytest.importorskip("jinja2")
    root = make_site(
        tmp_path / "site",
        {"theme": {"name": "jinja-mini"}, "build": {"template_engine": "jinja"}},
        {**JINJA_THEME, "source/pages/about.md": page("About", "About **us**.")},
    )
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/about/index.html")
    assert "<title>About</title>" in html
    assert '<a href="/about/">Return home</a>' in html
    assert "<strong>us</strong>" in html


def test_theme_and_engine_must_match(tmp_path, monkeypatch):
    # A Jinja theme cannot be rendered by the Django engine ...
    root = make_site(
        tmp_path / "site",
        {"theme": {"name": "jinja-mini"}, "build": {"template_engine": "django"}},
        JINJA_THEME,
    )
    monkeypatch.chdir(root)
    with pytest.raises(ConfigError, match="written for the 'jinja' template engine"):
        build_site(root)


def test_the_jinja_engine_reads_django_themes(tmp_path, monkeypatch):
    # ... but the Jinja engine reads Django-engine themes (engines.django_compat).
    root = make_site(tmp_path / "site", {"build": {"template_engine": "jinja"}})
    monkeypatch.chdir(root)
    build_site(root)
    assert "About us." in read(root, "output/about/index.html")


def test_extensions_can_register_template_engines(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {
            **_enabled(ENGINE),
            "theme": {"name": "jinja-mini"},
            "build": {"template_engine": "echo"},
        },
        {**JINJA_THEME, "themes/jinja-mini/theme.yaml": JINJA_THEME[
            "themes/jinja-mini/theme.yaml"
        ].replace("engine: jinja", "engine: echo")},
    )
    monkeypatch.chdir(root)
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        build_site(root)
    assert read(root, "output/about/index.html") == "<p>echo layouts/document.html About</p>"


# -- Phase 5: one extension class -------------------------------------------


def _hook_extension_classes():
    from wg_contracts import Extension

    calls: list[str] = []

    class Both(Extension):
        name = "both"

        def register_build_hooks(self, registry):
            registry.register("after_build", self.after_build)

        def after_build(self, **kwargs):
            calls.append("after_build")

        def before_page_rendered(self, page):
            calls.append(f"before:{page.title}")

        def inject_css(self, page):
            return "/extra.css"

    return Both, calls


def test_hook_methods_on_an_extension_run_once(tmp_path, monkeypatch):
    import sys
    import types

    from tests.site_factory import build_site, make_site, read

    both, calls = _hook_extension_classes()
    module = types.ModuleType("wg_test_unified_ext")
    module.Both = both
    monkeypatch.setitem(sys.modules, "wg_test_unified_ext", module)
    root = make_site(
        tmp_path / "site",
        {
            "extensions": {
                "enabled": ["CollectionIndexerPlugin", "wg_test_unified_ext:Both"]
            }
        },
    )
    monkeypatch.chdir(root)
    build_site(root)
    assert calls.count("after_build") == 1  # registered by hand and by name: once
    assert "before:About" in calls
    assert 'href="/extra.css"' in read(root, "output/about/index.html")


def test_one_base_class_for_plugins_and_extensions():
    from plugins.base_plugin import BasePlugin
    from wg_contracts import BaseExtension, Extension

    assert BaseExtension is Extension
    assert issubclass(BasePlugin, Extension)
