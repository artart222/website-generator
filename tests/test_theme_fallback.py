"""Phase 1.5: theme layout contract and fallback to ``document``."""

from __future__ import annotations

import pytest
from core.errors import TemplateError

from tests.site_factory import build_site, make_site, page, read

THEMES = ["docs-basic", "editorial-ledger", "midnight-zine", "minimal-blog", "sunlit-notes"]

PRODUCT_SITE = {
    "content": {
        "collections": {
            "shop": {
                "path": "./source/shop",
                "type": "product",
                "model": "page",
                "route": {"prefix": "shop"},
                "layout": "product",
                "index": {"enabled": True, "layout": "collection", "output_path": "shop/index.html"},
            }
        }
    }
}


@pytest.mark.parametrize("theme", THEMES)
def test_every_theme_builds_a_site_with_a_product_layout(tmp_path, monkeypatch, theme):
    site = make_site(
        tmp_path / theme,
        {**PRODUCT_SITE, "theme": {"name": theme}},
        {"source/shop/tray.md": page("Copper Tray", "A tray.")},
    )
    monkeypatch.chdir(site)
    build_site(site)

    html = read(site, "output/shop/copper-tray/index.html")
    assert "Copper Tray" in html


def test_missing_layout_falls_back_to_document_with_a_warning(tmp_path, monkeypatch, caplog):
    site = make_site(
        tmp_path / "s",
        {"theme": {"name": "docs-basic"}},
        {"source/pages/odd.md": page("Odd Layout", "Body text.", layout="does-not-exist")},
    )
    monkeypatch.chdir(site)
    build_site(site, caplog=caplog)
    assert "Body text." in read(site, "output/odd-layout/index.html")
    assert "no 'does-not-exist' layout" in caplog.text


def test_theme_without_document_layout_fails_clearly(tmp_path, monkeypatch):
    site = make_site(tmp_path / "s", {"theme": {"name": "broken"}})
    broken = site / "themes" / "broken"
    (broken / "layouts").mkdir(parents=True)
    (broken / "theme.yaml").write_text("name: broken\n", encoding="utf-8")
    (broken / "layouts" / "base.html").write_text("{% block content %}{% endblock %}", encoding="utf-8")
    monkeypatch.chdir(site)
    with pytest.raises(TemplateError, match="must provide layouts/document.html"):
        build_site(site)


def test_unknown_block_is_skipped(tmp_path, monkeypatch, caplog):
    site = make_site(
        tmp_path / "s",
        {},
        {
            "source/pages/blocks.md": page(
                "Blocks",
                "",
                blocks=[{"type": "nope"}, {"type": "rich_text", "content": {"html": "<p>kept</p>"}}],
            )
        },
    )
    monkeypatch.chdir(site)
    build_site(site, caplog=caplog)
    assert "no block template 'blocks/nope.html'" in caplog.text
