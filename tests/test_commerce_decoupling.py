"""Phase 4a: wg-core builds without wg-commerce; commerce adds its own bits."""

from __future__ import annotations

import os
from pathlib import Path

from site_factory import REPO_ROOT, build_site, make_site, page, read
from wg_commerce.catalog import catalog_entries, normalize_product
from wg_commerce.presentation import (
    PRODUCT_CONTEXT_KEYS,
    format_price_display,
    product_context,
)

CORE = REPO_ROOT / "packages" / "wg-core"


def _product_files() -> dict[str, str]:
    return {
        "source/shop/lamp.md": page(
            "Desk Lamp",
            "A lamp.",
            type="product",
            layout="product",
            sku="LAMP-1",
            price=1250000,
            price_compare_at=1500000,
            currency="IRR",
            availability="in_stock",
        ),
    }


def _shop_config(enabled: list[str]) -> dict:
    return {
        "content": {
            "collections": {
                "shop": {
                    "path": "./source/shop",
                    "type": "product",
                    "model": "product",
                    "route": {"prefix": "shop"},
                    "layout": "product",
                }
            }
        },
        "extensions": {"enabled": enabled},
    }


# -- 4.1: price / currency / stock keys -----------------------------------


def test_core_page_context_has_no_commerce_keys():
    source = (CORE / "core" / "page.py").read_text(encoding="utf-8")
    for key in PRODUCT_CONTEXT_KEYS:
        assert key not in source
    assert "format_price_display" not in (CORE / "core" / "presentation.py").read_text(encoding="utf-8")


def test_product_context_prefers_model_data_and_formats():
    ctx = product_context(
        {"price": 1250000, "currency": "IRR"},
        {"price": 1, "price_compare_at": 1500000.0, "availability": "pre_order"},
    )
    assert ctx["page_price"] == 1250000
    assert ctx["page_price_display"] == "1,250,000"
    assert ctx["page_compare_price_display"] == "1,500,000"
    assert ctx["page_currency"] == "IRR"
    assert ctx["page_availability_label"] == "pre order"
    assert format_price_display(None) == "" and format_price_display(12.5) == "12.50"


def test_without_commerce_pages_get_no_price_keys(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", _shop_config(["CollectionIndexerPlugin"]), _product_files())
    monkeypatch.chdir(root)
    project = build_site(root)
    lamp = next(p for p in project.site.get_pages() if p.title == "Desk Lamp")
    context = lamp.get_context(header="")
    for key in PRODUCT_CONTEXT_KEYS:
        assert key not in context
    assert "1,250,000" not in read(root, "output/shop/desk-lamp/index.html")


def test_with_commerce_the_plugin_adds_price_keys(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", _shop_config(["wg-commerce"]), _product_files())
    monkeypatch.chdir(root)
    project = build_site(root)
    assert "CommercePlugin" in [type(p).__name__ for p in project.plugin_manager.plugins]
    html = read(root, "output/shop/desk-lamp/index.html")
    assert "1,250,000" in html or "۱٬۲۵۰٬۰۰۰" in html


def test_core_package_never_imports_commerce():
    offenders = []
    for path in CORE.rglob("*.py"):
        if "build" in path.parts or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "import wg_commerce" in text or "from wg_commerce" in text:
            offenders.append(os.fspath(path.relative_to(REPO_ROOT)))
    assert offenders == []


def test_cli_does_not_import_commerce_or_runtime_at_module_level():
    text = Path(REPO_ROOT / "cli.py").read_text(encoding="utf-8")
    top = text.split("\ndef ", 1)[0]
    assert "wg_commerce" not in top.replace('"wg_runtime.mock_server"', "")


# -- 4.2: "Buy now" and prices on listing cards -----------------------------


def _shop_with_index(enabled: list[str]) -> dict:
    config = _shop_config(enabled)
    config["content"]["collections"]["shop"]["index"] = {
        "enabled": True,
        "layout": "collection",
        "title": "Shop",
        "output_path": "shop/index.html",
    }
    return config


def test_core_indexer_has_no_commerce_code():
    source = (CORE / "plugins" / "collection_indexer.py").read_text(encoding="utf-8")
    for needle in ("buy_now", "price", "currency", "availability", "wg-commerce", "purchase-panel"):
        assert needle not in source, needle


def test_listing_without_commerce_has_no_buy_button_or_price(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        _shop_with_index(["CollectionIndexerPlugin", "TaxonomyPlugin"]),
        _product_files(),
    )
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/shop/index.html")
    assert "Desk Lamp" in html
    assert "purchase-panel" not in html
    assert "collection-index__price" not in html


def test_listing_with_commerce_has_price_and_buy_button(tmp_path, monkeypatch):
    files = _product_files()
    files["source/shop/lamp.md"] = files["source/shop/lamp.md"].replace("title:", "tags:\n- light\ntitle:")
    root = make_site(
        tmp_path / "site",
        _shop_with_index(["wg-commerce", "CollectionIndexerPlugin", "TaxonomyPlugin"]),
        files,
    )
    monkeypatch.chdir(root)
    build_site(root)
    for listing in ("output/shop/index.html", "output/tags/light/index.html"):
        html = read(root, listing)
        assert "collection-index__price" in html, listing
        assert "#purchase-panel" in html, listing
        assert "in stock" in html, listing


# -- 4.3: runtime catalog products behind the CatalogSourcePort -------------


def test_core_discovery_does_not_interpret_products():
    source = (CORE / "core" / "discovery.py").read_text(encoding="utf-8")
    for needle in ("sku", "price", "currency", "availability", "variant", "RuntimeCatalogIngestor"):
        assert needle not in source, needle


def test_normalize_product_takes_variant_fallbacks():
    entry = normalize_product(
        {"name": "Tray", "variants": [{"sku": "T-1", "price": 900, "currency": "IRR"}]},
        {"model": "product", "layout": "product"},
        lambda text: text.lower(),
    )
    assert entry is not None
    assert entry["slug"] == "tray" and entry["sku"] == "T-1" and entry["price"] == 900
    assert entry["currency"] == "IRR" and entry["availability"] == "in_stock"
    assert entry["layout"] == "product" and entry["type"] == "product"
    assert normalize_product({"name": " "}, {}, str) is None


def test_catalog_entries_only_answers_for_runtime_catalog_collections():
    snapshot = {"products": [{"name": "A"}, "junk", {"title": ""}]}
    assert catalog_entries("blog", {"type": "blog"}, snapshot, str) is None
    assert catalog_entries("shop", {"type": "runtime_catalog"}, None, str) == []
    assert catalog_entries("shop", {"type": "runtime_catalog"}, {"products": {}}, str) == []
    entries = catalog_entries("shop", {"type": "runtime_catalog"}, snapshot, str)
    assert [e["title"] for e in entries] == ["A"]


def test_runtime_catalog_without_commerce_warns_and_adds_nothing(tmp_path, monkeypatch, caplog):
    config = {
        "content": {"collections": {"shop": {"type": "runtime_catalog", "model": "page", "route": {"prefix": "shop"}}}},
        "extensions": {"enabled": []},
    }
    root = make_site(tmp_path / "site", config)
    monkeypatch.chdir(root)
    project = build_site(root, caplog=caplog)
    project.runtime_catalog_snapshot = {"products": [{"name": "Ghost"}]}
    from core.discovery import ExternalCollectionLoader

    loader = ExternalCollectionLoader(project.context)
    before = len(project.site.get_pages())
    loader.load_collection("shop", config["content"]["collections"]["shop"], None)
    assert len(project.site.get_pages()) == before
    assert "need the wg-commerce extension" in caplog.text


# -- 4.4: the blog starter builds with the shop packages missing ------------

_BLOCKED_BUILD = r"""
import importlib.abc, sys

class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"wg_commerce", "wg_runtime"}:
            raise ModuleNotFoundError(f"No module named {name!r}")
        return None

sys.meta_path.insert(0, Block())
import cli
site = sys.argv[1]
assert cli.main(["init", site, "--starter", sys.argv[2]]) == 0
assert cli.main(["build", "--config", site + "/config.yaml"]) == 0
loaded = sorted(m for m in sys.modules if m.split(".")[0] in {"wg_commerce", "wg_runtime"})
assert not loaded, loaded
print("OK")
"""


def test_blog_docs_portfolio_starters_build_without_commerce_or_runtime(tmp_path):
    import subprocess
    import sys

    for starter in ("blog", "docs", "portfolio"):
        site = tmp_path / starter
        result = subprocess.run(
            [sys.executable, "-c", _BLOCKED_BUILD, str(site), starter],
            cwd=site.parent,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": os.fspath(REPO_ROOT)},
            check=False,
        )
        assert result.returncode == 0, result.stderr[-2000:]
        assert result.stdout.strip().endswith("OK")
        assert (site / "output" / "index.html").exists()
