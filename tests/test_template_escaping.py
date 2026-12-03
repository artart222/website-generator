"""Phase 1.3: generated HTML is escaped, and "Buy now" needs commerce."""

from __future__ import annotations

from tests.site_factory import base_config, build_site, make_site, page, read

EVIL = "<script>alert(1)</script>"

SHOP = {
    "content": {
        "collections": {
            "shop": {
                "path": "./source/shop",
                "type": "product",
                "model": "product",
                "route": {"prefix": "shop"},
                "layout": "product",
                "index": {"enabled": True, "layout": "collection", "output_path": "shop/index.html"},
            }
        }
    }
}

PRODUCT = page(
    "Copper Tray",
    "A tray.",
    sku="COPPER-TRAY",
    price=3290000,
    currency="IRR",
    availability="in_stock",
)


def test_collection_index_escapes_titles_and_summaries(tmp_path, monkeypatch):
    site = make_site(
        tmp_path / "s",
        {"site": {"navigation": [{"title": f"Nav {EVIL}", "url": "/x/"}]}},
        {"source/blog/evil.md": page(f"Evil {EVIL}", "Body", summary=f"Sum {EVIL} & co")},
    )
    monkeypatch.chdir(site)
    project = build_site(site)

    index_html = read(site, "output/blog/index.html")
    assert EVIL not in index_html
    assert "Evil &lt;script&gt;alert(1)&lt;/script&gt;" in index_html
    assert "Sum &lt;script&gt;alert(1)&lt;/script&gt; &amp; co" in index_html
    # The legacy header HTML built in Python is escaped too.
    assert EVIL not in project.site.populate_header()
    assert EVIL not in read(site, "output/index.html")


def test_blog_index_has_no_buy_now_without_commerce(tmp_path, monkeypatch):
    site = make_site(tmp_path / "s", SHOP, {"source/shop/tray.md": PRODUCT})
    monkeypatch.chdir(site)
    build_site(site)
    assert "Buy now" not in read(site, "output/blog/index.html")
    shop_index = read(site, "output/shop/index.html")
    assert "Buy now" not in shop_index
    assert "3,290,000" not in shop_index


def test_buy_now_only_on_products_when_commerce_is_enabled(tmp_path, monkeypatch):
    site = make_site(
        tmp_path / "s",
        {**SHOP, "extensions": {"enabled": ["wg-commerce", *base_config()["extensions"]["enabled"]]}},
        {"source/shop/tray.md": PRODUCT},
    )
    monkeypatch.chdir(site)
    build_site(site)
    assert "Buy now" not in read(site, "output/blog/index.html")
    shop_index = read(site, "output/shop/index.html")
    assert "Buy now" in shop_index
    assert "#purchase-panel" in shop_index


def test_footer_has_no_raw_markdown_backticks():
    from tests.site_factory import REPO_ROOT

    for footer in (REPO_ROOT / "themes").glob("*/partials/footer.html"):
        assert "`" not in footer.read_text(encoding="utf-8"), footer
