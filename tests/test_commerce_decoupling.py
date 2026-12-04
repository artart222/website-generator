"""Phase 4a: wg-core builds without wg-commerce; commerce adds its own bits."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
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


# -- 4.5: product layout and shop islands live in wg-commerce ----------------

COMMERCE = REPO_ROOT / "packages" / "wg-commerce" / "wg_commerce"
THEMES = REPO_ROOT / "packages" / "wg-themes" / "wg_themes" / "themes"


def test_product_layout_and_islands_ship_with_commerce():
    assert (COMMERCE / "templates" / "layouts" / "product.html").is_file()
    assert (COMMERCE / "islands" / "commerce.js").is_file()
    assert not list(THEMES.glob("*/layouts/product.html"))
    core_js = (CORE / "core" / "frontend_manager.py").read_text(encoding="utf-8")
    for needle in ("commerce/", "Checkout", "wg-cart", "mountProductGallery", "order_status"):
        assert needle not in core_js, needle


def test_layout_resolution_uses_conventional_paths():
    from core.config import Config
    from core.theme_manager import ThemeManager
    from utils.fs_manager import FileSystemManager

    manager = ThemeManager(Config(), FileSystemManager())
    assert manager.resolve_layout("document") == "layouts/document.html"
    assert manager.resolve_layout("product") == "layouts/product.html"
    assert manager.resolve_layout("layouts/custom.html") == "layouts/custom.html"


def _islands_js(tmp_path, monkeypatch, enabled: list[str], site: dict | None = None) -> str:
    config = _shop_config(enabled)
    if site:
        config["site"] = site
    config["frontend"] = {"targets": [{"name": "ui", "type": "static_islands_bundle"}], "islands": []}
    root = make_site(tmp_path / "site", config, _product_files())
    monkeypatch.chdir(root)
    build_site(root)
    return read(root, "output/assets/frontend/wg-islands.js")


def test_core_islands_script_has_no_shop_code(tmp_path, monkeypatch):
    script = _islands_js(tmp_path, monkeypatch, [])
    assert "commerce/" not in script and "wg-cart" not in script
    assert "__WG_EXTENSION_ISLANDS__" not in script


def test_commerce_islands_are_included_and_register(tmp_path, monkeypatch):
    import shutil
    import subprocess

    script = _islands_js(tmp_path, monkeypatch, ["wg-commerce"])
    assert "wg.register('commerce/cart', mountCart);" in script
    node = shutil.which("node")
    if node is None:
        return
    harness = (
        "global.window = {location: {search: ''}};"
        "global.document = {addEventListener: function () {}, querySelectorAll: function () { return []; }};"
        + script
        + ";console.log(Object.keys(window.wgIslands.components).sort().join(','));"
    )
    result = subprocess.run([node, "-e", harness], capture_output=True, text=True, encoding="utf-8", check=True)
    assert result.stdout.strip() == "commerce/cart,commerce/checkout_button,commerce/order_status"


def test_product_page_without_product_layout_in_theme_uses_commerce_layout(tmp_path, monkeypatch):
    config = _shop_config(["wg-commerce"])
    config["theme"] = {"name": "docs-basic"}
    root = make_site(tmp_path / "site", config, _product_files())
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/shop/desk-lamp/index.html")
    assert 'data-layout="product"' in html and 'id="purchase-panel"' in html


def test_product_page_without_commerce_falls_back_to_document(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", _shop_config([]), _product_files())
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/shop/desk-lamp/index.html")
    assert 'class="page page--document"' in html and "purchase-panel" not in html


# -- 4.6: core starters without payments; the shop starters come from commerce


def test_core_starters_have_no_shop_runtime_or_payment_settings():
    import yaml
    from core.starters import CORE_STARTERS, starter_builder

    source = (CORE / "core" / "starters.py").read_text(encoding="utf-8")
    for needle in ("payments:", "commerce/", "runtime_target", "integrations:", "checkout"):
        assert needle not in source, needle
    for starter in CORE_STARTERS:
        files = starter_builder(starter)()
        config = yaml.safe_load(files[Path("config.yaml")])
        assert "runtime" not in config and "integrations" not in config, starter
        assert "wg-commerce" not in config["extensions"]["enabled"], starter


def test_store_starters_come_from_the_commerce_entry_points():
    from importlib import metadata

    from core.starters import OPTIONAL_STARTERS, starter_builder

    names = {ep.name for ep in metadata.entry_points(group="wg.starters")}
    assert set(OPTIONAL_STARTERS) <= names
    files = starter_builder("store-ir-payments")()
    assert "iran_gateway" in files[Path("config.yaml")]
    assert "wg-commerce" in files[Path("config.yaml")]
    assert starter_builder("store").__module__ == "wg_commerce.starters"


def test_store_starter_without_commerce_explains_the_extra(tmp_path, monkeypatch, capsys):
    from core import starters

    import cli

    monkeypatch.setattr(starters, "_entry_point_starter", lambda name: None)
    target = tmp_path / "shop"
    assert cli.main(["init", str(target), "--starter", "store"]) == 2
    assert 'pip install "website-generator[commerce]"' in capsys.readouterr().err
    assert not target.exists()


def test_unknown_starter_is_still_an_error():
    from core.starters import starter_builder

    with pytest.raises(ValueError):
        starter_builder("nope")


# -- 4.7: multi-item cart (islands script, run under node when available)

CART_HARNESS = r"""
var store = {};
var fetches = [];
function el(dataset) {
  return {
    dataset: dataset || {}, q: {}, listeners: {}, children: [], textContent: '', style: {},
    disabled: false, className: '', value: '',
    setAttribute: function () {},
    addEventListener: function (type, fn) { this.listeners[type] = fn; },
    appendChild: function (child) { this.children.push(child); },
    set innerHTML(value) { this.children = []; },
    querySelector: function (selector) { return this.q[selector] || null; }
  };
}
var docq = {'#qty': {value: '2'}};
global.window = {
  location: {search: '', href: '', origin: 'https://shop.test'},
  addEventListener: function () {},
  localStorage: {
    getItem: function (key) { return key in store ? store[key] : null; },
    setItem: function (key, value) { store[key] = String(value); }
  }
};
global.document = {
  addEventListener: function () {},
  querySelectorAll: function () { return []; },
  querySelector: function (selector) { return docq[selector] || null; },
  createElement: function () { return el(); }
};
global.fetch = function (url, options) {
  fetches.push({url: url, options: options});
  var body = /public-config/.test(url)
    ? {targets: [{name: 'commerce-api', public_base_url: 'https://api.test'}]}
    : {order_id: 'ORD-1', redirect_url: 'https://shop.test/order-status/?order_id=ORD-1'};
  return Promise.resolve({ok: true, status: 200, json: function () { return Promise.resolve(body); }});
};
__SCRIPT__
function product(sku, price) {
  var panel = el({wgSku: sku, wgPrice: price, wgCurrency: 'IRR', wgProductTitle: sku, wgQuantitySelector: '#qty'});
  panel.q['[data-add-to-cart]'] = el();
  panel.q['[data-buy-now]'] = el();
  panel.q['[data-checkout-feedback]'] = el();
  window.wgIslands.components['commerce/checkout_button'](panel);
  return panel;
}
var lamp = product('LAMP', '100');
lamp.q['[data-add-to-cart]'].listeners.click();
lamp.q['[data-add-to-cart]'].listeners.click();
docq['#qty'].value = '1';
product('CUP', '50').q['[data-add-to-cart]'].listeners.click();
var cart = el();
['[data-cart-list]', '[data-cart-total]', '[data-cart-checkout]', '[data-checkout-feedback]'].forEach(function (s) {
  cart.q[s] = el();
});
window.wgIslands.components['commerce/cart'](cart);
var rows = cart.q['[data-cart-list]'].children.length;
cart.q['[data-cart-checkout]'].listeners.click();
setTimeout(function () {
  var checkout = fetches.filter(function (f) { return /checkout\/session/.test(f.url); })[0];
  console.log(JSON.stringify({
    rows: rows,
    lines: JSON.parse(checkout.options.body).lines,
    cartAfter: JSON.parse(store['wg-cart']).items.length,
    redirect: window.location.href,
    lastOrder: store['wg-last-order-id']
  }));
}, 20);
"""


def test_cart_collects_several_products_and_checks_them_out_together(tmp_path, monkeypatch):
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = _islands_js(tmp_path, monkeypatch, ["wg-commerce"])
    harness = CART_HARNESS.replace("__SCRIPT__", script)
    result = subprocess.run([node, "-e", harness], capture_output=True, text=True, encoding="utf-8", check=False)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout.strip().splitlines()[-1])
    assert data["rows"] == 2
    # the same product twice is one line; only sku and quantity are sent (no prices)
    assert data["lines"] == [{"sku": "LAMP", "quantity": 4}, {"sku": "CUP", "quantity": 1}]
    assert data["cartAfter"] == 0 and data["lastOrder"] == "ORD-1"
    assert data["redirect"].endswith("order_id=ORD-1")


# -- 4.8: card-to-card on the static site

STATUS_HARNESS = r"""
function el(dataset) {
  return {
    dataset: dataset || {}, q: {}, listeners: {}, children: [], attributes: {}, className: '', value: '',
    _text: '',
    get textContent() {
      return this._text + this.children.map(function (child) { return child.textContent; }).join('|');
    },
    set textContent(value) { this._text = value; this.children = []; },
    setAttribute: function (name, value) { this.attributes[name] = value; },
    addEventListener: function (type, fn) { this.listeners[type] = fn; },
    appendChild: function (child) { this.children.push(child); },
    querySelector: function (selector) { return this.q[selector] || null; }
  };
}
global.window = {
  location: {search: '?order_id=ORD-9', href: '', origin: 'https://shop.test'},
  addEventListener: function () {},
  localStorage: {getItem: function () { return null; }, setItem: function () {}}
};
global.URLSearchParams = URLSearchParams;
global.document = {
  addEventListener: function () {},
  querySelectorAll: function () { return []; },
  querySelector: function () { return null; },
  createElement: function () { return el(); }
};
var order = __ORDER__;
global.fetch = function (url) {
  var body = /public-config/.test(url)
    ? {targets: [{name: 'commerce-api', public_base_url: 'https://api.test'}]}
    : order;
  return Promise.resolve({ok: true, status: 200, json: function () { return Promise.resolve(body); }});
};
__SCRIPT__
var box = el();
['[data-order-status-form]', '[data-order-status-input]', '[data-order-status-result]'].forEach(function (s) {
  box.q[s] = el();
});
window.wgIslands.components['commerce/order_status'](box);
setTimeout(function () { console.log(box.q['[data-order-status-result]'].textContent); }, 20);
"""


def _order_status_text(tmp_path, monkeypatch, order: dict, site: dict | None = None) -> str:
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = _islands_js(tmp_path, monkeypatch, ["wg-commerce"], site)
    harness = STATUS_HARNESS.replace("__SCRIPT__", script).replace("__ORDER__", json.dumps(order))
    env = {**os.environ, "TZ": "Asia/Tehran"}
    result = subprocess.run([node, "-e", harness], capture_output=True, text=True, encoding="utf-8", check=False, env=env)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_order_status_shows_card_to_card_instructions_and_nothing_to_fill(tmp_path, monkeypatch):
    order = {
        "order_id": "ORD-9", "status": "pending_payment", "total_amount": "7172200.00", "currency": "IRR",
        "lines": [{"title": "Tray", "sku": "T", "quantity": 2, "price": "3290000.00", "currency": "IRR"}],
        "metadata": {"payment_method": "manual", "payment_instructions": {
            "card_number": "6037-9911-2222-3333", "account_holder": "Sara", "instructions": "Keep the receipt."}},
        "awaiting_seller_confirmation": True,
    }
    text = _order_status_text(tmp_path, monkeypatch, order)
    assert "ORD-9" in text and "pending payment" in text
    assert "Amount to transfer: IRR 7,172,200" in text
    assert "6037-9911-2222-3333" in text and "Sara" in text and "Keep the receipt." in text
    assert "The seller checks the transfer" in text
    paid = _order_status_text(tmp_path / "paid", monkeypatch, {**order, "status": "paid", "awaiting_seller_confirmation": False})
    assert "paid" in paid and "6037" not in paid


def test_store_starters_default_to_card_to_card_and_mark_the_mock_dev_only():
    import yaml
    from core.starters import starter_builder

    for name in ("store", "store-ir-payments"):
        text = starter_builder(name)()[Path("config.yaml")]
        payments = yaml.safe_load(text)["integrations"]["payments"]
        assert payments["default"] == "card_to_card"
        assert payments["providers"]["card_to_card"]["adapter"] == "commerce.payment.manual"
        assert "Development only" in text


def test_demo_site_defaults_to_card_to_card_and_marks_the_mock_dev_only():
    import yaml

    from tests.site_factory import REPO_ROOT

    text = (REPO_ROOT / "config.yaml").read_text(encoding="utf-8")
    payments = yaml.safe_load(text)["integrations"]["payments"]
    assert payments["default"] == "card_to_card"
    provider = payments["providers"]["card_to_card"]
    assert provider["adapter"] == "commerce.payment.manual"
    assert provider["card_number"] == "0000-0000-0000-0000"
    assert "Development only" in text
    # Product pages check out with the default method.
    for path in (REPO_ROOT / "source" / "shop").glob("*.md"):
        page = path.read_text(encoding="utf-8")
        if "checkout_provider:" in page:
            assert "checkout_provider: card_to_card" in page
            assert "iran_gateway" not in page



# -- 4.9: rial by default, Persian digits and Jalali dates in the shop islands

PERSIAN_ORDER = {
    "order_id": "ORD-7", "status": "paid", "total_amount": "7172200.00", "currency": "IRR",
    "created_at": "2026-03-21T08:30:00Z",
    "lines": [{"title": "سینی", "sku": "T", "quantity": 2, "price": "3290000.00", "currency": "IRR"}],
    "metadata": {}, "awaiting_seller_confirmation": False,
}


def test_persian_order_status_shows_rial_persian_digits_and_a_jalali_date(tmp_path, monkeypatch):
    text = _order_status_text(tmp_path, monkeypatch, PERSIAN_ORDER, {"language": "fa"})
    assert "۷٬۱۷۲٬۲۰۰ ریال" in text  # rial by default
    assert "سینی ×۲ - ۶٬۵۸۰٬۰۰۰ ریال" in text
    assert "تاریخ سفارش: ۱ فروردین ۱۴۰۵، ۱۲:۰۰" in text  # 08:30 UTC = 12:00 Tehran
    assert "پرداخت‌شده" in text and "تومان" not in text


def test_toman_is_only_shown_when_the_site_opts_in(tmp_path, monkeypatch):
    text = _order_status_text(tmp_path, monkeypatch, PERSIAN_ORDER, {"language": "fa", "currency_display": "toman"})
    assert "۷۱۷٬۲۲۰ تومان" in text and "ریال" not in text


def test_english_site_keeps_gregorian_dates_and_latin_digits(tmp_path, monkeypatch):
    text = _order_status_text(tmp_path, monkeypatch, PERSIAN_ORDER)
    assert "Ordered on: 21 March 2026, 12:00" in text and "IRR 7,172,200" in text


def test_persian_store_starter_pages_have_persian_shop_labels_and_rial(tmp_path, monkeypatch):
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    root = tmp_path / "shop"
    scaffold_starter(root, "store", FileSystemManager(), language="fa")
    monkeypatch.chdir(root)
    build_site(root)
    cart = read(root, "output/cart/index.html")
    assert "سبد خرید شما" in cart and "ثبت سفارش" in cart
    product = read(root, "output/shop/sample-product/index.html")
    assert "افزودن به سبد" in product and "خرید" in product
    status = read(root, "output/order-status/index.html")
    assert "بررسی وضعیت" in status and "شمارهٔ سفارش" in status
    listing = read(root, "output/shop/index.html")
    assert "۴۹۰٬۰۰۰ ریال" in listing and "تومان" not in listing
