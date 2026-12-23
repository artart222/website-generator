"""``wg check``: guardrails for published commerce products."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from core.linkcheck import check_output, check_products, load_source_products

from cli import main
from tests.site_factory import REPO_ROOT, make_site


def _make_html_out(tmp_path: Path) -> Path:
    out = tmp_path / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(
        "<html><body><main><h1>Shop</h1></main></body></html>", encoding="utf-8"
    )
    return out


def _product(**overrides):
    data = {
        "title": "Tea Set",
        "layout": "product",
        "sku": "TEA-01",
        "price": 1890000,
        "currency": "IRR",
        "images": ["/assets/tea.jpg"],
        "_file": "source/shop/tea-set.md",
        "_is_product": True,
    }
    data.update(overrides)
    return data


def test_valid_published_product_passes(tmp_path):
    out = _make_html_out(tmp_path)
    assert check_products([_product()]) == []
    assert check_output(out, products=[_product()]).errors == 0


def test_variant_fallback_and_persian_digit_price_pass():
    item = _product(
        sku="",
        price=None,
        images=[],
        image="/assets/hero.png",
        variants=[{"sku": "VAR-01", "price": "۱٬۸۹۰٬۰۰۰", "currency": "IRR"}],
    )
    assert check_products([item]) == []


def test_toman_currency_with_positive_price_passes():
    assert check_products([_product(currency="IRT", price=150000)]) == []


@pytest.mark.parametrize(
    "flags",
    [
        {"draft": True},
        {"draft": "true"},
        {"published": False},
        {"published": "false"},
        {"status": "draft"},
        {"status": "unpublished"},
        {"status": "archived"},
    ],
)
def test_unpublished_products_are_skipped(flags):
    incomplete = _product(sku="", price=0, images=[], **flags)
    assert check_products([incomplete]) == []


def test_missing_image_sku_and_invalid_price_are_reported(tmp_path):
    broken = _product(title="Broken Mug", sku="  ", price=0, images=["", "  "])
    problems = check_output(_make_html_out(tmp_path), products=[broken]).problems
    assert {p.rule for p in problems} == {
        "product-missing-image",
        "product-missing-sku",
        "product-invalid-price",
    }
    assert all(p.severity == "error" for p in problems)
    assert all("Broken Mug" in p.message for p in problems)


@pytest.mark.parametrize("bad_price", [None, "", 0, -500, "free", True, float("nan"), float("inf")])
def test_invalid_prices_fail(bad_price):
    problems = check_products([_product(price=bad_price)])
    assert [p.rule for p in problems] == ["product-invalid-price"]


def test_non_product_page_objects_are_ignored():
    blog_post = SimpleNamespace(
        title="Hello",
        slug="hello",
        layout="document",
        model_name="post",
        page_type="blog",
        collection_config={"model": "post"},
        metadata={},
        model_data={},
        draft=False,
        image="",
        is_collection_index=False,
        is_taxonomy_page=False,
        is_not_found_page=lambda: False,
    )
    assert check_products([blog_post]) == []


def test_demo_repo_products_pass_guardrail():
    import yaml

    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text(encoding="utf-8"))
    class _Cfg:
        def get(self, key, default=None):
            cur = cfg
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return default
            return cur

    products = load_source_products(_Cfg(), base_dir=REPO_ROOT)
    assert len(products) == 3
    assert check_products(products) == []


def test_cli_check_no_build_flags_incomplete_published_product(tmp_path, capsys, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {
            "content": {
                "source_directory": "./source",
                "collections": {
                    "shop": {
                        "path": "./source/shop",
                        "type": "product",
                        "model": "product",
                        "layout": "product",
                        "route": {"prefix": "shop"},
                    }
                },
            }
        },
        files={
            "source/shop/good.md": (
                "---\ntitle: Good Tray\nsku: T-1\nprice: 1000000\n"
                "images:\n  - /assets/tray.svg\n---\nNice tray.\n"
            ),
            "source/shop/draft.md": (
                "---\ntitle: Draft Tray\ndraft: true\n---\nWork in progress.\n"
            ),
            "source/shop/bad.md": (
                "---\ntitle: Bad Tray\nprice: -10\n---\nMissing photo and sku.\n"
            ),
        },
    )
    out = root / "output"
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text("<html><body><h1>Ok</h1></body></html>", encoding="utf-8")
    monkeypatch.chdir(root)
    code = main(["check", "--no-build", "--json", "--config", str(root / "config.yaml")])
    assert code == 1
    payload = json.loads(capsys.readouterr().out)
    rules = {p["rule"] for p in payload["problems"]}
    assert rules == {"product-missing-image", "product-missing-sku", "product-invalid-price"}
    assert all("bad.md" in p["file"] for p in payload["problems"])
