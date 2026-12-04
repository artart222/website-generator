"""``FrontendCustomizer``: the example plugin for the context and asset-injection hooks."""

from __future__ import annotations

from core.plugin_manager import builtin_plugin_classes

from tests.site_factory import build_site, make_site, read

CUSTOMIZER = {
    "body_class": "custom-body",
    "container_class": "custom-container",
    "extra_css": ["/styles/extra.css"],
    "extra_js": ["/scripts/extra.js"],
}


def _site(tmp_path, monkeypatch, overrides):
    config = {"extensions": {"enabled": ["FrontendCustomizer"]}, **overrides}
    root = make_site(tmp_path / "site", config)
    monkeypatch.chdir(root)
    build_site(root)
    return read(root, "output/about/index.html")


def test_is_a_builtin_plugin():
    assert "FrontendCustomizer" in builtin_plugin_classes()
    assert "BlogIndexerPlugin" not in builtin_plugin_classes()


def test_theme_customizer_adds_classes_and_assets(tmp_path, monkeypatch):
    html = _site(tmp_path, monkeypatch, {"theme": {"name": "minimal-blog", "customizer": CUSTOMIZER}})
    assert 'class="theme-shell custom-body"' in html
    assert "custom-container" in html
    assert 'href="/styles/extra.css"' in html
    assert 'src="/scripts/extra.js"' in html


def test_frontend_customizer_section_is_the_fallback(tmp_path, monkeypatch):
    html = _site(tmp_path, monkeypatch, {"frontend": {"customizer": {"body_class": "from-frontend"}}})
    assert "from-frontend" in html
    assert "/styles/extra.css" not in html


def test_without_settings_nothing_changes(tmp_path, monkeypatch):
    html = _site(tmp_path, monkeypatch, {})
    assert 'class="theme-shell "' in html or 'class="theme-shell"' in html
