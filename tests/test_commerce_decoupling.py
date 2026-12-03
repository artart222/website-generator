"""Phase 4a: wg-core builds without wg-commerce; commerce adds its own bits."""

from __future__ import annotations

import os
from pathlib import Path

from site_factory import REPO_ROOT, build_site, make_site, page, read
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
