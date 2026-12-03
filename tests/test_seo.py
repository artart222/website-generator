"""Phase 2.6: the wg-seo extension (meta, Open Graph, JSON-LD, hreflang, robots.txt)."""

from __future__ import annotations

import json
import re

import pytest
from extensions.wg_seo.seo import json_ld_script, og_locale, truncate

from tests.site_factory import base_config, build_site, make_site, page, read

PLUGINS = base_config()["extensions"]["enabled"]
THEMES = ["minimal-blog", "docs-basic", "editorial-ledger", "midnight-zine", "sunlit-notes"]
SHOP = {
    "shop": {
        "path": "./source/shop",
        "type": "product",
        "model": "product",
        "route": {"prefix": "shop"},
        "layout": "product",
        "index": {
            "enabled": True,
            "layout": "collection",
            "output_path": "shop/index.html",
            "title": "Shop",
        },
    }
}
PRODUCT = page(
    "Copper Tray",
    "A tray.",
    sku="COPPER-TRAY",
    price=3290000,
    currency="IRR",
    availability="in_stock",
    images=["/assets/tray.png"],
    description="Hammered copper tray.",
)


def _site(tmp_path, monkeypatch, overrides=None, files=None, *, commerce=True, name="site"):
    enabled = ["wg-seo", *PLUGINS]
    if commerce:
        enabled.insert(0, "wg-commerce")
    config = {
        "site": {"base_url": "https://example.com/repo", "description": "A test site."},
        "content": {"collections": {**base_config()["content"]["collections"], **SHOP}},
        "extensions": {"enabled": enabled},
    }
    from tests.site_factory import deep_merge

    root = make_site(
        tmp_path / name,
        deep_merge(config, overrides or {}),
        {"source/shop/tray.md": PRODUCT, **(files or {})},
    )
    monkeypatch.chdir(root)
    build_site(root)
    return root


def _json_ld(html: str) -> list[dict]:
    blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.DOTALL)
    return [json.loads(block) for block in blocks]


def _meta(html: str, key: str) -> list[str]:
    return re.findall(rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)">', html)


def test_product_page_has_canonical_og_and_product_offer(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch)
    html = read(root, "output/shop/copper-tray/index.html")

    assert "<title>Copper Tray | Test Site</title>" in html
    assert '<link rel="canonical" href="https://example.com/repo/shop/copper-tray/">' in html
    assert _meta(html, "description") == ["Hammered copper tray."]
    assert _meta(html, "og:type") == ["product"]
    assert _meta(html, "og:url") == ["https://example.com/repo/shop/copper-tray/"]
    assert _meta(html, "og:image") == ["https://example.com/repo/assets/tray.png"]
    assert _meta(html, "twitter:card") == ["summary_large_image"]

    product, crumbs = _json_ld(html)
    assert product["@type"] == "Product"
    assert product["sku"] == "COPPER-TRAY"
    assert product["offers"] == {
        "@type": "Offer",
        "url": "https://example.com/repo/shop/copper-tray/",
        "price": "3290000",
        "priceCurrency": "IRR",
        "availability": "https://schema.org/InStock",
    }
    assert [item["name"] for item in crumbs["itemListElement"]] == ["Test Site", "Shop", "Copper Tray"]
    assert crumbs["itemListElement"][1]["item"] == "https://example.com/repo/shop/"


def test_no_product_markup_without_commerce(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch, commerce=False)
    types = [item["@type"] for item in _json_ld(read(root, "output/shop/copper-tray/index.html"))]
    assert types == ["BreadcrumbList"]


def test_blog_post_and_home_page(tmp_path, monkeypatch):
    root = _site(
        tmp_path,
        monkeypatch,
        {"site": {"author": "Artin"}},
        {
            "source/blog/first-post.md": page(
                "First Post",
                "Body text.",
                date="2026-01-02 10:15:30",
                tags=["python"],
                updated="2026-02-01",
            )
        },
    )
    post = read(root, "output/blog/first-post/index.html")
    article = _json_ld(post)[0]
    assert article["@type"] == "BlogPosting"
    assert article["headline"] == "First Post"
    assert article["datePublished"] == "2026-01-02T10:15:30"
    assert article["dateModified"] == "2026-02-01"
    assert article["author"] == [{"@type": "Person", "name": "Artin"}]
    assert article["keywords"] == "python"
    assert _meta(post, "og:type") == ["article"]
    assert _meta(post, "article:tag") == ["python"]
    assert _meta(post, "description") == ["Body text."]

    home = read(root, "output/index.html")
    assert "<title>Test Site</title>" in home
    website = _json_ld(home)[0]
    assert website == {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "Test Site",
        "url": "https://example.com/repo/",
        "inLanguage": "en",
        "description": "A test site.",
    }


def test_front_matter_overrides_and_noindex(tmp_path, monkeypatch):
    root = _site(
        tmp_path,
        monkeypatch,
        files={
            "source/pages/about.md": page(
                "About",
                "About us.",
                seo={"title": "About the shop", "description": "Custom.", "image": "/img/a.png"},
                noindex=True,
            )
        },
    )
    html = read(root, "output/about/index.html")
    assert "<title>About the shop | Test Site</title>" in html
    assert _meta(html, "description") == ["Custom."]
    assert _meta(html, "robots") == ["noindex, follow"]
    assert _meta(html, "og:image") == ["https://example.com/repo/img/a.png"]
    assert "about" not in read(root, "output/sitemap.xml")


def test_description_falls_back_to_the_body_and_is_truncated(tmp_path, monkeypatch):
    long_body = "word " * 100
    root = _site(tmp_path, monkeypatch, files={"source/pages/about.md": page("About", long_body)})
    (description,) = _meta(read(root, "output/about/index.html"), "description")
    assert len(description) <= 160
    assert description.endswith("…")


def test_hreflang_and_og_locale_on_a_persian_site(tmp_path, monkeypatch):
    root = _site(
        tmp_path,
        monkeypatch,
        {"site": {"language": "fa"}, "seo": {"alternates": {"en": "https://en.example.com"}}},
        {"source/pages/about.md": page("درباره", "متن.", slug="about", translations={"ar": "/ar/about/"})},
    )
    html = read(root, "output/about/index.html")
    links = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', html))
    assert links == {
        "ar": "https://example.com/repo/ar/about/",
        "en": "https://en.example.com/about/",
        "fa": "https://example.com/repo/about/",
        "x-default": "https://en.example.com/about/",
    }
    assert _meta(html, "og:locale") == ["fa_IR"]
    assert sorted(_meta(html, "og:locale:alternate")) == ["ar_AR", "en_US"]


def test_robots_txt_points_at_the_sitemap_under_base_path(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch, {"seo": {"robots": {"disallow": ["/drafts/"]}}})
    robots = read(root, "output/robots.txt")
    assert "User-agent: *" in robots
    assert "Disallow: /repo/drafts/" in robots
    assert "Sitemap: https://example.com/repo/sitemap.xml" in robots


def test_robots_txt_can_be_disabled_or_provided_by_the_site(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch, {"seo": {"robots": {"enabled": False}}}, name="off")
    assert not (root / "output" / "robots.txt").exists()

    own = _site(
        tmp_path,
        monkeypatch,
        {"seo": {"robots": {"file": "./robots.txt"}}},
        {"robots.txt": "User-agent: *\nDisallow: /\n"},
        name="own",
    )
    assert read(own, "output/robots.txt") == "User-agent: *\nDisallow: /\n"


def test_json_ld_cannot_close_the_script_tag():
    script = json_ld_script({"name": "</script><script>alert(1)</script>"})
    assert script.count("</script>") == 1
    assert "<\\/script>" in script


def test_helpers():
    assert og_locale("fa-IR") == "fa_IR"
    assert og_locale("en") == "en_US"
    assert truncate("a" * 10, 20) == "a" * 10


@pytest.mark.parametrize("theme", THEMES)
def test_every_theme_prints_the_seo_head(tmp_path, monkeypatch, theme):
    root = _site(tmp_path, monkeypatch, {"theme": {"name": theme}})
    html = read(root, "output/about/index.html")
    assert html.count("<title>") == 1
    assert _meta(html, "og:title") == ["About | Test Site"]
    assert html.count('rel="canonical"') == 1


@pytest.mark.parametrize("theme", THEMES)
def test_themes_keep_basic_tags_without_wg_seo(tmp_path, monkeypatch, theme):
    root = make_site(tmp_path / "site", {"theme": {"name": theme}})
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/about/index.html")
    assert "<title>About</title>" in html
    assert 'rel="canonical"' in html
    assert "og:title" not in html
    assert not (root / "output" / "robots.txt").exists()
