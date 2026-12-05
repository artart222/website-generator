"""Several sites in one runtime/studio process (Phase 5)."""

from __future__ import annotations

import json
import os
from decimal import Decimal
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.urls import reverse
from wg_contracts.django_sites import check_sites, check_unassigned_rows
from wg_contracts.sites import (
    SitesConfigError,
    activate,
    current_site_key,
    load_sites,
    match_site,
    site_subdir,
)
from wg_runtime.runtime.integrations.registry import integrations_config_path
from wg_runtime.runtime.models import (
    Coupon,
    InventoryItem,
    Order,
    Product,
    ProductVariant,
)
from wg_studio.audit import record
from wg_studio.models import StudioAuditEvent, StudioRun
from wg_studio.publishing import studio_target
from wg_studio.site import config_path, site_root, studio_data_dir

SITES_YAML = """
sites:
  - key: tea
    name: Tea House
    config: tea/config.yaml
    hosts: [tea.example, www.tea.example]
  - key: books
    config: books/config.yaml
    path: /books
  - key: shop
    config: shop/config.yaml
    path: /books/shop
  - key: main
    config: main/config.yaml
    default: true
"""


def _write_site(root: Path, name: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "config.yaml").write_text(
        f"version: 2\nsite:\n  name: {name}\n  language: fa\n  base_url: https://{name}.example\n"
        "build:\n  output_directory: ./output\n",
        encoding="utf-8",
    )


@pytest.fixture
def sites(tmp_path, monkeypatch, settings):
    for key in ("tea", "books", "shop", "main"):
        _write_site(tmp_path / key, key)
    sites_file = tmp_path / "sites.yaml"
    sites_file.write_text(SITES_YAML, encoding="utf-8")
    monkeypatch.setenv("WG_SITES_FILE", str(sites_file))
    monkeypatch.setenv("WG_STUDIO_DATA_DIR", str(tmp_path / "studio-data"))
    settings.ALLOWED_HOSTS = ["*"]
    return tmp_path


def _catalog(sku_price: str = "1000000") -> None:
    product = Product.objects.create(name="Tray", slug="tray")
    variant = ProductVariant.objects.create(product=product, sku="TRAY", label="One", price=sku_price, currency="IRR")
    InventoryItem.objects.create(variant=variant, sku="TRAY", available_quantity=5)


def _check(client: Client, path: str = "/coupons/check", **extra):
    return client.post(
        path,
        data=json.dumps({"coupon": "NOWRUZ", "lines": [{"sku": "TRAY", "quantity": 1}]}),
        content_type="application/json",
        **extra,
    )


# -- the sites file -------------------------------------------------------------


def test_sites_are_matched_by_host_then_longest_path_then_default(sites):
    assert [spec.key for spec in load_sites()] == ["tea", "books", "shop", "main"]
    assert match_site("WWW.Tea.Example:8000", "/books/x")[0].key == "tea"
    assert match_site("other.example", "/books/shop/cart") == (load_sites()[2], "/books/shop")
    assert match_site("other.example", "/books") == (load_sites()[1], "/books")
    assert match_site("other.example", "/booksx")[0].key == "main"
    assert load_sites()[0].root == (sites / "tea").resolve()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("sites: []", "non-empty"),
        ("sites:\n  - key: Bad Key\n    config: a.yaml\n    default: true", "lower-case"),
        ("sites:\n  - key: a\n    config: a.yaml\n    hosts: [x]\n  - key: a\n    config: b.yaml\n    hosts: [y]", "twice"),
        ("sites:\n  - key: a\n    config: a.yaml\n    hosts: [x]\n  - key: b\n    config: b.yaml\n    hosts: [X]", "two sites"),
        ("sites:\n  - key: a\n    config: a.yaml", "needs 'hosts'"),
        ("sites:\n  - key: a\n    hosts: [x]", "'config'"),
        ("sites:\n  - key: a\n    config: a.yaml\n    path: shop", "/shop"),
        ("sites:\n  - {key: a, config: a.yaml, default: true}\n  - {key: b, config: b.yaml, default: true}", "Only one"),
    ],
)
def test_a_wrong_sites_file_is_refused_with_a_clear_message(tmp_path, monkeypatch, text, message):
    path = tmp_path / "sites.yaml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setenv("WG_SITES_FILE", str(path))
    with pytest.raises(SitesConfigError, match=message):
        load_sites()
    errors = check_sites()
    assert [error.id for error in errors] == ["wg_sites.E001"]


def test_the_system_check_reports_missing_configs_and_a_shared_studio_database(sites, monkeypatch):
    assert check_sites() == []
    (sites / "books" / "config.yaml").unlink()
    monkeypatch.delenv("WG_STUDIO_DATA_DIR")
    assert sorted(problem.id for problem in check_sites()) == ["wg_sites.E002", "wg_sites.W002"]


def test_single_site_mode_is_unchanged(monkeypatch, tmp_path):
    monkeypatch.delenv("WG_SITES_FILE", raising=False)
    assert load_sites() == ()
    assert current_site_key() is None
    assert site_subdir(tmp_path) == tmp_path
    assert check_sites() == []


# -- requests -------------------------------------------------------------------


@pytest.mark.django_db
def test_each_site_sees_only_its_own_products_and_coupons(sites):
    with activate("tea"):
        _catalog("1000000")
        Coupon.objects.create(code="NOWRUZ", kind=Coupon.KIND_FIXED, value=Decimal(100000), currency="IRR")
    with activate("books"):
        _catalog("2000000")  # the same slug and SKU are fine in another site
    tea = _check(Client(), HTTP_HOST="tea.example")
    assert tea.status_code == 200, tea.content
    assert tea.json()["discount_amount"] == "100000.00"
    books = _check(Client(), "/books/coupons/check", HTTP_HOST="other.example")
    assert books.status_code == 400
    assert books.json()["reason"] == "not_found"
    main = _check(Client(), HTTP_HOST="other.example")
    assert main.status_code == 400  # the default site has no products at all
    assert Product.objects.count() == 2  # outside a request: every site
    with activate("books"):
        assert Product.objects.get().variants.get().price == Decimal("2000000.00")
        assert not Coupon.objects.exists()


@pytest.mark.django_db
def test_a_path_site_keeps_its_prefix_in_urls(sites):
    response = Client().get("/books/studio/", HTTP_HOST="other.example")
    assert response.status_code == 302
    assert response["Location"].startswith("/books/studio/login/")
    with activate("tea"):
        assert reverse("coupon-check") == "/coupons/check"


@pytest.mark.django_db
def test_a_request_that_matches_no_site_is_not_found(tmp_path, monkeypatch, settings):
    _write_site(tmp_path / "tea", "tea")
    path = tmp_path / "sites.yaml"
    path.write_text("sites:\n  - {key: tea, config: tea/config.yaml, hosts: [tea.example]}\n", encoding="utf-8")
    monkeypatch.setenv("WG_SITES_FILE", str(path))
    settings.ALLOWED_HOSTS = ["*"]
    assert Client().get("/coupons/check", HTTP_HOST="nobody.example").status_code == 404


@pytest.mark.django_db
def test_orders_are_scoped_and_new_rows_take_the_active_site(sites):
    with activate("tea"):
        order = Order.objects.create(currency="IRR")
    assert order.site_key == "tea"
    with activate("books"):
        assert not Order.objects.filter(pk=order.pk).exists()
    assert Order.all_sites.get(pk=order.pk).site_key == "tea"


# -- per-site files and settings ---------------------------------------------


def test_config_and_folders_follow_the_active_site(sites, monkeypatch):
    monkeypatch.setenv("WG_STUDIO_PUBLISH_DIR", str(sites / "public"))
    with activate("books"):
        assert site_root() == (sites / "books").resolve()
        assert config_path() == (sites / "books" / "config.yaml").resolve()
        assert integrations_config_path() == str((sites / "books" / "config.yaml").resolve())
        assert studio_data_dir() == (sites / "studio-data").resolve()  # one shared database
        assert studio_target()["root"] == str(sites / "public" / "books")
    assert studio_target({"WG_STUDIO_PUBLISH_DIR": "/srv/www", "WG_STUDIO_SITE_KEY": "tea"})["root"] == os.path.join(
        "/srv/www", "tea"
    )  # the platform's own separator


def test_the_accounting_export_is_one_file_per_site(sites, monkeypatch):
    from wg_commerce.extension import accounting_export_path

    monkeypatch.setenv("WG_ACCOUNTING_EXPORT_FILE", str(sites / "exports" / "orders.jsonl"))
    with activate("tea"):
        assert accounting_export_path({}).name == "orders.tea.jsonl"
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE")
    monkeypatch.setenv("WG_RUNTIME_DATA_DIR", str(sites / "data"))
    with activate("books"):
        path = accounting_export_path({})
    assert (sites / "data" / "sites" / "books") in path.parents


# -- studio ----------------------------------------------------------------------


@pytest.mark.django_db
def test_studio_runs_and_activity_are_per_site(sites):
    with activate("tea"):
        StudioRun.objects.create(kind="build")
        record("owner", "studio.test", "tea thing")
    with activate("books"):
        assert not StudioRun.objects.exists()
        assert not StudioAuditEvent.objects.filter(action="studio.test").exists()
    with activate("tea"):
        assert StudioRun.objects.get().site_key == "tea"


@pytest.mark.django_db
def test_a_build_runs_in_its_own_site(sites, monkeypatch):
    from wg_studio import jobs

    seen = {}

    def fake_execute(run_id):
        seen["key"] = current_site_key()
        seen["root"] = site_root()

    monkeypatch.setattr(jobs, "_execute", fake_execute)
    with activate("books"):
        run = StudioRun.objects.create(kind="build")
    jobs.execute(run.pk)
    assert seen == {"key": "books", "root": (sites / "books").resolve()}


# -- moving single-site data -------------------------------------------------------


@pytest.mark.django_db
def test_assign_site_data_reports_first_then_moves_legacy_rows(sites):
    _catalog()  # made with no site active: legacy single-site rows
    Order.objects.create(currency="IRR")
    with activate("books"):
        Order.objects.create(currency="IRR")
    warnings = check_unassigned_rows(databases=["default"])
    assert [warning.id for warning in warnings] == ["wg_sites.W001"]
    assert "assign_site_data" in warnings[0].hint

    out = StringIO()
    call_command("assign_site_data", "tea", stdout=out)
    assert "runtime.Product: 1" in out.getvalue() and "Nothing changed" in out.getvalue()
    assert Product.all_sites.get().site_key == ""

    call_command("assign_site_data", "tea", "--apply", stdout=StringIO())
    assert Product.all_sites.get().site_key == "tea"
    assert sorted(Order.all_sites.values_list("site_key", flat=True)) == ["books", "tea"]
    assert check_unassigned_rows(databases=["default"]) == []
    again = StringIO()
    call_command("assign_site_data", "tea", "--apply", stdout=again)
    assert "already belongs" in again.getvalue()
    with pytest.raises(CommandError, match="Unknown site"):
        call_command("assign_site_data", "nope")


@pytest.mark.django_db
def test_assign_site_data_needs_several_sites(monkeypatch):
    monkeypatch.delenv("WG_SITES_FILE", raising=False)
    with pytest.raises(CommandError, match="only one site"):
        call_command("assign_site_data", "tea")
