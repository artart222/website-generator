"""wg-studio (Phase 3): the self-hosted panel."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from tests.site_factory import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import studio_messages
from core.l10n import LocaleSettings, format_money
from wg_studio.auth import OWNER_GROUP, is_owner, make_owner

PASSWORD = "a-long-owner-passphrase-42"


@pytest.fixture
def site_dir(tmp_path, monkeypatch):
    root = tmp_path / "site"
    (root / "source" / "blog").mkdir(parents=True)
    config = {
        "version": 2,
        "site": {"name": "Tea House", "language": "fa", "base_url": "https://example.com"},
        "content": {
            "source_directory": "./source",
            "collections": {
                "blog": {
                    "path": "./source/blog",
                    "type": "blog",
                    "model": "post",
                    "route": {"prefix": "blog"},
                    "layout": "document",
                },
                "pages": {"path": "./source", "type": "page", "model": "page", "route": {"prefix": ""}},
            },
        },
        "theme": {"name": "minimal-blog"},
        "build": {"output_directory": "./output", "asset_dirs": []},
        "extensions": {"enabled": ["CollectionIndexerPlugin", "SitemapPlugin"]},
    }
    (root / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (root / "source" / "index.md").write_text("---\ntitle: Home\n---\n\nHello.\n", encoding="utf-8")
    monkeypatch.setenv("WG_STUDIO_SITE_DIR", str(root))
    monkeypatch.setenv("WG_STUDIO_DATA_DIR", str(tmp_path / "studio-data"))
    return root


@pytest.fixture
def owner(db):
    user, _ = make_owner("owner", PASSWORD)
    return user


@pytest.fixture
def owner_client(owner):
    client = Client()
    assert client.login(username="owner", password=PASSWORD)
    return client


# -- 3.1: package, one owner role, fa/en ----------------------------------


def test_studio_is_mounted_by_the_runtime_when_installed():
    assert "wg_studio" in settings.INSTALLED_APPS
    assert settings.WG_STUDIO_ENABLED is True


@pytest.mark.django_db
def test_pages_are_persian_and_rtl_by_default(site_dir):
    response = Client().get("/studio/login/")
    html = response.content.decode()
    assert response.status_code == 200
    assert '<html lang="fa" dir="rtl">' in html
    assert "ورود به استودیو" in html
    assert response["Content-Language"] == "fa"


@pytest.mark.django_db
def test_browser_language_does_not_override_the_persian_default(site_dir):
    html = Client(HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9").get("/studio/login/").content.decode()
    assert 'lang="fa"' in html


@pytest.mark.django_db
def test_language_switch_is_a_post_and_sets_english(site_dir, owner_client):
    assert owner_client.get("/studio/language/").status_code == 405
    response = owner_client.post("/studio/language/", {"language": "en", "next": "/studio/"})
    assert response.status_code == 302 and response["Location"] == "/studio/"
    html = owner_client.get("/studio/").content.decode()
    assert '<html lang="en" dir="ltr">' in html and "Dashboard" in html
    owner_client.post("/studio/language/", {"language": "fa", "next": "/studio/"})
    assert "پیشخوان" in owner_client.get("/studio/").content.decode()


@pytest.mark.django_db
def test_language_switch_refuses_open_redirects(site_dir, owner_client):
    response = owner_client.post("/studio/language/", {"language": "en", "next": "https://evil.example/"})
    assert response["Location"] == "/studio/"


@pytest.mark.django_db
def test_anonymous_users_are_sent_to_login(site_dir):
    response = Client().get("/studio/")
    assert response.status_code == 302
    assert response["Location"].startswith("/studio/login/?next=/studio/")


@pytest.mark.django_db
def test_only_the_owner_can_sign_in(site_dir, owner):
    user_model = get_user_model()
    user_model.objects.create_user("staffer", password=PASSWORD, is_staff=True)
    client = Client()
    response = client.post("/studio/login/", {"username": "staffer", "password": PASSWORD})
    assert response.status_code == 200
    assert "اجازهٔ استفاده از استودیو را ندارد" in response.content.decode()
    assert client.get("/studio/").status_code == 302
    response = client.post("/studio/login/", {"username": "owner", "password": PASSWORD})
    assert response.status_code == 302 and response["Location"] == "/studio/"
    assert client.get("/studio/").status_code == 200


@pytest.mark.django_db
def test_superuser_counts_as_owner_and_inactive_owner_does_not(owner):
    user_model = get_user_model()
    admin = user_model.objects.create_superuser("root", password=PASSWORD)
    assert is_owner(admin)
    owner.is_active = False
    assert not is_owner(owner)
    assert owner.groups.filter(name=OWNER_GROUP).exists()


@pytest.mark.django_db
def test_dashboard_shows_the_site_from_wg_studio_site_dir(site_dir, owner_client):
    html = owner_client.get("/studio/").content.decode()
    assert "Tea House" in html
    assert str(site_dir) in html


@pytest.mark.django_db
def test_dashboard_explains_a_missing_config(tmp_path, monkeypatch, owner_client):
    monkeypatch.setenv("WG_STUDIO_SITE_DIR", str(tmp_path / "nowhere"))
    html = owner_client.get("/studio/").content.decode()
    assert "WG_STUDIO_SITE_DIR" in html


@pytest.mark.django_db
def test_logout_is_post_only(site_dir, owner_client):
    assert owner_client.get("/studio/logout/").status_code == 405
    assert owner_client.post("/studio/logout/").status_code == 302
    assert owner_client.get("/studio/").status_code == 302


@pytest.mark.django_db
def test_create_studio_owner_reads_the_password_from_the_environment(monkeypatch):
    monkeypatch.setenv("WG_STUDIO_OWNER_PASSWORD", PASSWORD)
    call_command("create_studio_owner", "seller")
    user = get_user_model().objects.get(username="seller")
    assert is_owner(user) and user.check_password(PASSWORD)
    monkeypatch.setenv("WG_STUDIO_OWNER_PASSWORD", "123")
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("create_studio_owner", "weak")


def test_every_studio_string_has_a_persian_translation():
    assert studio_messages.missing() == []
    po = studio_messages.PO_FILE
    mo = po.with_suffix(".mo")
    assert mo.exists() and mo.stat().st_size > 0


def test_cli_studio_explains_the_missing_extra(monkeypatch, capsys):
    from importlib import util

    import cli

    real = util.find_spec
    monkeypatch.setattr(util, "find_spec", lambda name, *a: None if name == "wg_studio" else real(name, *a))
    assert cli.main(["studio"]) == 2
    assert 'pip install "website-generator[studio]"' in capsys.readouterr().err


def test_cli_studio_environment_points_at_the_site(tmp_path):
    import cli

    env = cli.studio_environment(str(tmp_path), {})
    assert env["WG_STUDIO_SITE_DIR"] == str(tmp_path.resolve())
    assert env["WG_CONFIG_PATH"] == str(tmp_path.resolve() / "config.yaml")
    assert env["DJANGO_DEBUG"] == "True"


_STANDALONE = r"""
import importlib.abc, os, sys

class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"wg_commerce", "wg_runtime"}:
            raise ModuleNotFoundError(f"No module named {name!r}")
        return None

sys.meta_path.insert(0, Block())
os.environ["DJANGO_SETTINGS_MODULE"] = "wg_studio.settings"
import django
django.setup()
from django.conf import settings
from django.core.management import call_command
from django.test import Client
from django.test.utils import setup_test_environment
setup_test_environment()
call_command("migrate", verbosity=0)
from wg_studio.auth import make_owner
make_owner("owner", "a-long-owner-passphrase-42")
client = Client()
assert client.login(username="owner", password="a-long-owner-passphrase-42")
html = client.get("/studio/").content.decode()
assert 'lang="fa"' in html, html[:300]
assert client.get("/studio/products/").status_code == 404
import io, zipfile
backup = client.post("/studio/backup/download/")
assert backup.status_code == 200
names = zipfile.ZipFile(io.BytesIO(b"".join(backup.streaming_content))).namelist()
assert "database.json" in names and "site/config.yaml" in names, names
assert "/studio/products/" not in html
assert "wg_runtime.runtime" not in settings.INSTALLED_APPS
loaded = sorted(m for m in sys.modules if m.split(".")[0] in {"wg_commerce", "wg_runtime"})
assert not loaded, loaded
print("STANDALONE-OK")
"""


def run_standalone(script: str, site: Path, data: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("DJANGO_", "WG_", "RUNTIME_", "CELERY_", "PYTEST_"))
    }
    env.update(
        {
            "PYTHONPATH": os.fspath(REPO_ROOT),
            "WG_STUDIO_SITE_DIR": str(site),
            "WG_STUDIO_DATA_DIR": str(data),
            "DJANGO_DEBUG": "True",
        }
    )
    return subprocess.run(
        [sys.executable, "-c", script, *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=site,
        check=False,
    )


def test_standalone_studio_runs_without_runtime_or_commerce(site_dir, tmp_path):
    result = run_standalone(_STANDALONE, site_dir, tmp_path / "data")
    assert result.returncode == 0, result.stderr[-3000:]
    assert "STANDALONE-OK" in result.stdout
    assert (tmp_path / "data" / "studio.sqlite3").exists()


# -- 3.2: pages and posts ------------------------------------------------------

POST_TEXT = """---
title: Hello
slug: hello
tags:
- tea
date: 2026-11-30
---

# Hello

First post.
"""


def _write_post(site_dir: Path) -> Path:
    post = site_dir / "source" / "blog" / "hello.md"
    post.write_text(POST_TEXT, encoding="utf-8")
    return post


def _edit_url(rel: str) -> str:
    from urllib.parse import urlencode

    return "/studio/content/edit/?" + urlencode({"file": rel})


def _edit_form(client: Client, rel: str) -> dict[str, str]:
    form = client.get(_edit_url(rel)).context["form"]
    data = {name: form[name].value() for name in form.fields}
    return {key: ("" if value is None else str(value)) for key, value in data.items() if value is not False}


def test_front_matter_round_trip_keeps_unicode_and_plain_dates():
    from core.content_files import compose, split_front_matter

    text = compose({"title": "سلام دنیا", "date": "2026-12-04", "tags": ["چای"]}, "متن\r\n")
    assert "title: سلام دنیا\n" in text and "date: 2026-12-04\n" in text
    meta, body = split_front_matter(text)
    assert meta["title"] == "سلام دنیا" and body.strip() == "متن"


@pytest.mark.django_db
def test_content_list_groups_files_by_their_most_specific_collection(site_dir, owner_client):
    _write_post(site_dir)
    html = owner_client.get("/studio/content/").content.decode()
    assert "source/blog/hello.md" in html and "source/index.md" in html
    groups = {
        col.name: [entry.rel for entry in items]
        for col, items in owner_client.get("/studio/content/").context["groups"]
    }
    assert groups == {"blog": ["source/blog/hello.md"], "pages": ["source/index.md"]}


@pytest.mark.django_db
def test_new_post_is_created_like_wg_new(site_dir, owner_client):
    assert owner_client.get("/studio/content/new/").status_code == 405
    response = owner_client.post("/studio/content/new/", {"collection": "blog", "title": "چای سبز"})
    assert response.status_code == 302 and "file=source%2Fblog%2F" in response["Location"]
    created = site_dir / "source" / "blog" / "چای-سبز.md"
    text = created.read_text(encoding="utf-8")
    assert text.startswith("---\ntitle: چای سبز\nslug: چای-سبز\ntype: blog\nlayout: document\n")
    again = owner_client.post("/studio/content/new/", {"collection": "blog", "title": "چای سبز"}, follow=True)
    assert "از قبل وجود دارد" in again.content.decode()


@pytest.mark.django_db
def test_editing_saves_front_matter_and_body(site_dir, owner_client):
    post = _write_post(site_dir)
    data = _edit_form(owner_client, "source/blog/hello.md")
    assert data["extra"].startswith("tags:")
    data.update(title="Hello again", body="# Hello\n\nSecond line.", draft="on", action="save")
    response = owner_client.post(_edit_url("source/blog/hello.md"), data)
    assert response.status_code == 302
    text = post.read_text(encoding="utf-8")
    assert text.startswith("---\ntitle: Hello again\nslug: hello\ntags:\n- tea\ndate: 2026-11-30\ndraft: true\n---\n")
    assert text.endswith("Second line.\n")
    from processor.factory import create_content_processor

    processor = create_content_processor("md")
    processor.process(text)
    assert processor.get_metadata()["draft"] is True


@pytest.mark.django_db
def test_saving_refuses_to_overwrite_a_file_changed_elsewhere(site_dir, owner_client):
    post = _write_post(site_dir)
    data = _edit_form(owner_client, "source/blog/hello.md")
    post.write_text(POST_TEXT.replace("First post.", "Edited in a text editor."), encoding="utf-8")
    data.update(body="from the browser", action="save")
    response = owner_client.post(_edit_url("source/blog/hello.md"), data)
    assert response.status_code == 200
    assert "Edited in a text editor." in post.read_text(encoding="utf-8")


@pytest.mark.django_db
def test_extra_front_matter_must_be_a_mapping_without_known_fields(site_dir, owner_client):
    _write_post(site_dir)
    data = _edit_form(owner_client, "source/blog/hello.md")
    data.update(extra="title: twice", action="save")
    response = owner_client.post(_edit_url("source/blog/hello.md"), data)
    assert response.status_code == 200 and response.context["form"].errors["extra"]
    data.update(extra="- a list", action="save")
    assert owner_client.post(_edit_url("source/blog/hello.md"), data).context["form"].errors["extra"]


@pytest.mark.django_db
def test_preview_renders_markdown_in_a_sandbox_without_saving(site_dir, owner_client):
    post = _write_post(site_dir)
    data = _edit_form(owner_client, "source/blog/hello.md")
    data.update(body="## Sub\n\n<script>alert(1)</script>", action="preview")
    html = owner_client.post(_edit_url("source/blog/hello.md"), data).content.decode()
    assert 'sandbox=""' in html
    assert "&lt;h2&gt;Sub&lt;/h2&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert post.read_text(encoding="utf-8") == POST_TEXT


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rel", ["../outside.md", "config.yaml", "/etc/passwd.md", "source/../../outside.md", "output/x.md", ""]
)
def test_editor_only_opens_markdown_inside_collections(site_dir, owner_client, rel):
    (site_dir.parent / "outside.md").write_text("---\ntitle: no\n---\n", encoding="utf-8")
    (site_dir / "output").mkdir(exist_ok=True)
    (site_dir / "output" / "x.md").write_text("x", encoding="utf-8")
    assert owner_client.get(_edit_url(rel)).status_code == 404


@pytest.mark.django_db
def test_content_pages_need_the_owner(site_dir):
    _write_post(site_dir)
    client = Client()
    assert client.get("/studio/content/").status_code == 302
    assert client.get(_edit_url("source/blog/hello.md")).status_code == 302
    assert client.post("/studio/content/new/", {"collection": "blog", "title": "x"}).status_code == 302
    assert not (site_dir / "source" / "blog" / "x.md").exists()


# -- 3.3: products, variants, stock ------------------------------------------


def _product(name="Desk Lamp", price="490000", stock=5):
    from wg_runtime.runtime.models import InventoryItem, Product, ProductVariant

    product = Product.objects.create(name=name, slug="desk-lamp")
    variant = ProductVariant.objects.create(
        product=product, sku="LAMP-1", label="Black", price=price, currency="IRR"
    )
    item = InventoryItem.objects.create(variant=variant, sku="LAMP-1", available_quantity=stock)
    return product, variant, item


@pytest.mark.django_db
def test_products_list_shows_rial_prices_in_persian(site_dir, owner_client):
    _product()
    html = owner_client.get("/studio/products/").content.decode()
    assert "Desk Lamp" in html and "۴۹۰٬۰۰۰ ریال" in html


@pytest.mark.django_db
def test_toman_is_only_shown_when_the_site_opts_in(site_dir, owner_client):
    config = yaml.safe_load((site_dir / "config.yaml").read_text(encoding="utf-8"))
    config["site"]["currency_display"] = "toman"
    (site_dir / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    _product()
    assert "۴۹٬۰۰۰ تومان" in owner_client.get("/studio/products/").content.decode()


@pytest.mark.django_db
def test_create_product_and_variant_with_initial_stock(site_dir, owner_client):
    from wg_runtime.runtime.models import AuditEvent, InventoryAdjustment, Product

    response = owner_client.post(
        "/studio/products/new/", {"name": "چراغ مطالعه", "slug": "", "description": "", "is_published": "on"}
    )
    product = Product.objects.get()
    assert response.status_code == 302 and response["Location"] == f"/studio/products/{product.pk}/"
    assert product.slug and product.slug.isascii()
    assert AuditEvent.objects.filter(action="studio.create", model_name="Product").exists()

    response = owner_client.post(
        f"/studio/products/{product.pk}/variants/new/",
        {"label": "مشکی", "sku": "LAMP-2", "price": "1200000", "currency": "irr", "is_published": "on",
         "initial_stock": "7"},
    )
    assert response.status_code == 302
    variant = product.variants.get()
    assert variant.currency == "IRR" and variant.inventory.available_quantity == 7
    adjustment = InventoryAdjustment.objects.get()
    assert adjustment.delta_available_quantity == 7 and adjustment.actor == "owner"
    assert adjustment.metadata == {"source": "studio"}


@pytest.mark.django_db
def test_new_variant_defaults_to_irr_on_a_persian_site(site_dir, owner_client):
    product, _variant, _item = _product()
    form = owner_client.get(f"/studio/products/{product.pk}/variants/new/").context["form"]
    assert form["currency"].value() == "IRR"


@pytest.mark.django_db
def test_negative_prices_are_refused(site_dir, owner_client):
    _product_obj, variant, _item = _product()
    response = owner_client.post(
        f"/studio/variants/{variant.pk}/",
        {"action": "variant", "variant-label": "Black", "variant-sku": "LAMP-1", "variant-price": "-1",
         "variant-currency": "IRR"},
    )
    assert response.status_code == 200 and response.context["form"].errors["price"]


@pytest.mark.django_db
def test_stock_changes_are_recorded_and_reserved_stock_is_kept_when_not_sent(site_dir, owner_client):
    from wg_runtime.runtime.models import AuditEvent, InventoryAdjustment

    _product_obj, variant, item = _product(stock=5)
    item.reserved_quantity = 2
    item.save()
    response = owner_client.post(
        f"/studio/variants/{variant.pk}/",
        {"action": "stock", "stock-available": "9", "stock-expected": "5", "stock-reason": "recount"},
    )
    assert response.status_code == 302
    item.refresh_from_db()
    assert (item.available_quantity, item.reserved_quantity) == (9, 2)
    adjustment = InventoryAdjustment.objects.get()
    assert adjustment.delta_available_quantity == 4 and adjustment.reason == "recount"
    assert AuditEvent.objects.filter(action="studio.inventory_adjust").count() == 1


@pytest.mark.django_db
def test_stock_is_not_overwritten_after_an_order_changed_it(site_dir, owner_client):
    from wg_runtime.runtime.models import InventoryAdjustment

    _product_obj, variant, item = _product(stock=5)
    item.available_quantity = 4  # an order took one after the page was opened
    item.save()
    response = owner_client.post(
        f"/studio/variants/{variant.pk}/",
        {"action": "stock", "stock-available": "10", "stock-expected": "5"},
        follow=True,
    )
    item.refresh_from_db()
    assert item.available_quantity == 4 and not InventoryAdjustment.objects.exists()
    assert "موجودی از زمان باز کردن" in response.content.decode()


@pytest.mark.django_db
def test_admin_and_studio_share_the_inventory_record(owner):
    from wg_runtime.runtime.inventory import set_available_quantity
    from wg_runtime.runtime.models import InventoryAdjustment

    _product_obj, _variant, item = _product(stock=1)
    set_available_quantity(item.pk, available=3, expected_available=None, actor="cli", source="test", action="t")
    assert InventoryAdjustment.objects.get().metadata == {"source": "test"}
    with pytest.raises(ValueError):
        set_available_quantity(item.pk, available=-1, expected_available=None, actor="cli")


@pytest.mark.django_db
def test_shop_pages_need_the_owner(site_dir):
    _product()
    assert Client().get("/studio/products/").status_code == 302


# -- 3.4: orders through the state machine -------------------------------------


@pytest.fixture
def manual_order(db, settings):
    import json

    from wg_runtime.runtime.models import Order

    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    _product()
    response = Client().post(
        "/checkout/session",
        data=json.dumps(
            {
                "provider": "card_to_card",
                "status_url": "https://shop.example/order-status/",
                "lines": [{"sku": "LAMP-1", "quantity": 2}],
                "metadata": {"customer_name": "سارا"},
            }
        ),
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    return Order.objects.get(order_id=response.json()["order_id"])


@pytest.mark.django_db
def test_order_list_and_detail_show_rial_totals_and_next_steps(site_dir, owner_client, manual_order):
    html = owner_client.get("/studio/orders/").content.decode()
    assert manual_order.order_id[:10] in html
    fa = LocaleSettings(language="fa", digits="persian", currency_display="rial")
    total = format_money(manual_order.total_amount, "IRR", fa)
    assert total.endswith(" ریال") and total in html
    assert "در انتظار پرداخت" in html
    html = owner_client.get(f"/studio/orders/{manual_order.order_id}/").content.decode()
    assert "پرداخت دریافت شد" in html and "لغو این سفارش" in html and "سارا" in html
    assert "0000-0000-0000-0000" in html
    filtered = owner_client.get("/studio/orders/?status=paid").content.decode()
    assert manual_order.order_id[:10] not in filtered


@pytest.mark.django_db
def test_seller_confirms_a_card_to_card_payment_then_marks_it_sent(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.models import AuditEvent, Order

    url = f"/studio/orders/{manual_order.order_id}/action/"
    assert owner_client.get(url).status_code == 405
    response = owner_client.post(url, {"action": "confirm_payment", "reference": "123456"})
    assert response.status_code == 302
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_PAID
    attempt = manual_order.payment_attempts.get(status="paid")
    assert attempt.reference == "123456" and attempt.metadata["confirmed_by"] == "owner"
    owner_client.post(url, {"action": "fulfill"})
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_FULFILLED
    moves = list(
        AuditEvent.objects.filter(action="order.status_transition", object_id=str(manual_order.pk))
        .order_by("timestamp", "pk")
        .values_list("metadata__to_status", flat=True)
    )
    assert moves == ["paid", "fulfilled"]
    html = owner_client.get(f"/studio/orders/{manual_order.order_id}/").content.decode()
    assert "ارسال‌شده" in html and "پرداخت دریافت شد" not in html


@pytest.mark.django_db
def test_invalid_moves_are_refused_by_the_state_machine(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.models import Order

    url = f"/studio/orders/{manual_order.order_id}/action/"
    response = owner_client.post(url, {"action": "fulfill"}, follow=True)
    assert "در وضعیت فعلی سفارش ممکن نیست" in response.content.decode()
    owner_client.post(url, {"action": "cancel"})
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_CANCELLED
    owner_client.post(url, {"action": "confirm_payment"})
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_CANCELLED
    owner_client.post(url, {"action": "status", "status": "paid"})
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_CANCELLED


@pytest.mark.django_db
def test_gateway_orders_cannot_be_confirmed_by_hand(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.models import Order

    manual_order.metadata = {}
    manual_order.provider = "local_gateway"
    manual_order.save()
    response = owner_client.post(
        f"/studio/orders/{manual_order.order_id}/action/", {"action": "confirm_payment"}, follow=True
    )
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_PENDING_PAYMENT
    assert "کارت‌به‌کارت نیست" in response.content.decode()


@pytest.mark.django_db
def test_order_pages_need_the_owner(site_dir, manual_order):
    from wg_runtime.runtime.models import Order

    client = Client()
    assert client.get("/studio/orders/").status_code == 302
    client.post(f"/studio/orders/{manual_order.order_id}/action/", {"action": "confirm_payment"})
    manual_order.refresh_from_db()
    assert manual_order.status == Order.STATUS_PENDING_PAYMENT


def test_panel_times_use_the_studio_time_zone(monkeypatch):
    import datetime as dt

    from django.utils import translation
    from wg_studio.money import when

    moment = dt.datetime(2026, 12, 3, 21, 0, tzinfo=dt.UTC)
    with translation.override("en"):
        assert when(moment) == "4 December 2026 00:30"
        monkeypatch.setenv("WG_STUDIO_TIME_ZONE", "UTC")
        assert when(moment).endswith("21:00")
    with translation.override("fa"):
        assert when(moment) == "۱۲ آذر ۱۴۰۵ ۲۱:۰۰"


# -- 3.5: site and theme settings ----------------------------------------------


def _theme_page(client: Client):
    return client.get("/studio/theme/")


@pytest.mark.django_db
def test_site_settings_change_only_their_keys_and_keep_a_backup(site_dir, owner_client, tmp_path):
    before = yaml.safe_load((site_dir / "config.yaml").read_text(encoding="utf-8"))
    response = owner_client.post(
        "/studio/theme/",
        {"action": "site", "name": "چای‌خانه", "language": "fa", "direction": "auto",
         "currency_display": "toman", "theme": "sunlit-notes"},
    )
    assert response.status_code == 302
    after = yaml.safe_load((site_dir / "config.yaml").read_text(encoding="utf-8"))
    assert after["site"]["name"] == "چای‌خانه" and after["site"]["currency_display"] == "toman"
    assert after["theme"]["name"] == "sunlit-notes"
    assert after["content"] == before["content"] and after["build"] == before["build"]
    backups = list((tmp_path / "studio-data" / "backups").glob("config.yaml.*"))
    assert len(backups) == 1 and yaml.safe_load(backups[0].read_text(encoding="utf-8")) == before


@pytest.mark.django_db
def test_unknown_theme_is_refused(site_dir, owner_client):
    response = owner_client.post(
        "/studio/theme/",
        {"action": "site", "name": "x", "language": "fa", "direction": "auto",
         "currency_display": "auto", "theme": "../../etc"},
    )
    assert response.status_code == 200 and response.context["site_form"].errors["theme"]


@pytest.mark.django_db
def test_tokens_are_saved_to_theme_settings_and_only_when_changed(site_dir, owner_client):
    form = _theme_page(owner_client).context["tokens_form"]
    data = {name: form[name].value() for name in form.fields}
    assert data["token__colors__accent"].startswith("#")
    data.update(action="tokens", token__colors__accent="#123456", token__radius__card="4px")
    response = owner_client.post("/studio/theme/", data)
    assert response.status_code == 302
    saved = yaml.safe_load((site_dir / "theme.settings.yaml").read_text(encoding="utf-8"))
    assert saved["tokens"]["colors"] == {"accent": "#123456"}
    assert saved["tokens"]["radius"] == {"card": "4px"}
    assert saved["preset"] == "default"


@pytest.mark.django_db
@pytest.mark.parametrize("value", ["red; } body { display:none", "</style><script>", "1px /* x */"])
def test_tokens_cannot_break_out_of_css(site_dir, owner_client, value):
    form = _theme_page(owner_client).context["tokens_form"]
    data = {name: form[name].value() for name in form.fields}
    data.update(action="tokens", token__radius__card=value)
    response = owner_client.post("/studio/theme/", data)
    assert response.status_code == 200
    assert not (site_dir / "theme.settings.yaml").exists()


@pytest.mark.django_db
def test_saved_tokens_reach_the_built_site(site_dir, owner_client, monkeypatch):
    form = _theme_page(owner_client).context["tokens_form"]
    data = {name: form[name].value() for name in form.fields}
    data.update(action="tokens", token__colors__accent="#123456")
    owner_client.post("/studio/theme/", data)
    from core.bootstrap import bootstrap
    from core.theme_manager import ThemeManager
    from utils.fs_manager import FileSystemManager

    monkeypatch.chdir(site_dir)
    manager = ThemeManager(bootstrap(str(site_dir / "config.yaml")), FileSystemManager())
    assert manager.project_settings["tokens"]["colors"]["accent"] == "#123456"


@pytest.mark.django_db
def test_eject_copies_a_theme_file_once(site_dir, owner_client):
    info = _theme_page(owner_client).context["info"]
    target = next(rel for rel in info.ejectable() if rel.endswith(".html"))
    owner_client.post("/studio/theme/", {"action": "eject", "target": target})
    assert (site_dir / "site-theme" / target).is_file()
    assert target in _theme_page(owner_client).content.decode()
    response = owner_client.post("/studio/theme/", {"action": "eject", "target": target}, follow=True)
    assert "نمی‌توان کپی کرد" in response.content.decode()
    response = owner_client.post("/studio/theme/", {"action": "eject", "target": "../config.yaml"}, follow=True)
    assert "نمی‌توان کپی کرد" in response.content.decode()


def test_eject_theme_file_refuses_paths_outside_the_theme(tmp_path):
    from core.theme_locator import eject_theme_file

    with pytest.raises(ValueError):
        eject_theme_file(tmp_path / "theme", tmp_path / "site-theme", "../secret")


# -- 3.6: build button ---------------------------------------------------------


@pytest.fixture
def sync_runs(monkeypatch):
    from wg_studio import jobs

    monkeypatch.setattr(jobs, "start_in_background", lambda work: work())


@pytest.mark.django_db
def test_build_button_runs_the_pipeline_and_keeps_a_log(site_dir, owner_client, sync_runs):
    from wg_studio.models import StudioRun

    assert owner_client.get("/studio/build/start/").status_code == 405
    response = owner_client.post("/studio/build/start/")
    run = StudioRun.objects.get()
    assert response["Location"] == f"/studio/runs/{run.pk}/"
    assert run.status == StudioRun.STATUS_SUCCEEDED, run.log
    assert "Building the site" in run.log and "Built" in run.log
    assert (site_dir / "output" / "index.html").is_file()
    html = owner_client.get(f"/studio/runs/{run.pk}/").content.decode()
    assert "موفق" in html and 'http-equiv="refresh"' not in html
    assert "بیلد #" in owner_client.get("/studio/build/").content.decode()


@pytest.mark.django_db
def test_a_failed_build_says_so_with_the_reason(site_dir, owner_client, sync_runs):
    from wg_studio.models import StudioRun

    (site_dir / "source" / "broken.md").write_text("---\n- not: a mapping\n---\n", encoding="utf-8")
    owner_client.post("/studio/build/start/")
    run = StudioRun.objects.get()
    assert run.status == StudioRun.STATUS_FAILED
    assert "ERROR" in run.log
    html = owner_client.get(f"/studio/runs/{run.pk}/").content.decode()
    assert "ناموفق" in html and 'role="alert"' in html


@pytest.mark.django_db
def test_only_one_run_at_a_time_and_stale_runs_expire(site_dir, owner_client):
    from datetime import timedelta

    from django.utils import timezone
    from wg_studio.models import StudioRun

    running = StudioRun.objects.create(status=StudioRun.STATUS_RUNNING)
    response = owner_client.post("/studio/build/start/", follow=True)
    assert "هنوز در جریان است" in response.content.decode()
    assert StudioRun.objects.count() == 1
    html = owner_client.get(f"/studio/runs/{running.pk}/").content.decode()
    assert 'http-equiv="refresh"' in html
    StudioRun.objects.filter(pk=running.pk).update(created_at=timezone.now() - timedelta(hours=2))
    owner_client.get("/studio/build/")
    running.refresh_from_db()
    assert running.status == StudioRun.STATUS_FAILED


def test_worker_builds_without_django(site_dir, tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "PYTEST_"))}
    result = subprocess.run(
        [sys.executable, "-m", "wg_studio.worker", "build", "--config", str(site_dir / "config.yaml")],
        cwd=site_dir, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().splitlines()[-1].startswith('WG_RESULT {"ok": true')
    assert "django" not in result.stdout.lower()


@pytest.mark.django_db
def test_build_pages_need_the_owner(site_dir):
    client = Client()
    assert client.get("/studio/build/").status_code == 302
    assert client.post("/studio/build/start/").status_code == 302


# -- 3.7: publish button (the 2.3 deploy API) ----------------------------------


def _add_target(site_dir: Path, name: str, target: dict) -> None:
    config = yaml.safe_load((site_dir / "config.yaml").read_text(encoding="utf-8"))
    config.setdefault("deploy", {}).setdefault("targets", {})[name] = target
    (site_dir / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")


@pytest.mark.django_db
def test_publish_targets_come_from_config_and_the_compose_folder(site_dir, owner_client, monkeypatch, tmp_path):
    html = owner_client.get("/studio/build/").content.decode()
    assert "هنوز مقصد انتشاری ندارید" in html
    _add_target(site_dir, "pages", {"adapter": "github_pages", "repository": "me/site"})
    monkeypatch.setenv("WG_STUDIO_PUBLISH_DIR", str(tmp_path / "www" / "current"))
    html = owner_client.get("/studio/build/").content.decode()
    assert 'value="pages"' in html and 'value="this_server"' in html and "GitHub Pages" in html


@pytest.mark.django_db
def test_publish_builds_and_copies_the_site_with_same_server(site_dir, owner_client, sync_runs, tmp_path, monkeypatch):
    from wg_studio.models import StudioRun

    web_root = tmp_path / "www" / "current"
    monkeypatch.setenv("WG_STUDIO_PUBLISH_DIR", str(web_root))
    assert owner_client.get("/studio/publish/start/").status_code == 405
    response = owner_client.post("/studio/publish/start/", {"target": "this_server"})
    run = StudioRun.objects.get()
    assert response["Location"] == f"/studio/runs/{run.pk}/"
    assert run.kind == "publish" and run.status == StudioRun.STATUS_SUCCEEDED, run.log
    assert (web_root / "index.html").is_file()
    assert run.url == "https://example.com" and "Copied" in run.log
    html = owner_client.get(f"/studio/runs/{run.pk}/").content.decode()
    assert "منتشر شد" in html and "https://example.com" in html
    config = yaml.safe_load((site_dir / "config.yaml").read_text(encoding="utf-8"))
    assert "deploy" not in config  # the Compose target is never written to config.yaml


@pytest.mark.django_db
def test_publish_refuses_unknown_targets_and_secrets_in_config(site_dir, owner_client, sync_runs, tmp_path):
    from wg_studio.models import StudioRun

    response = owner_client.post("/studio/publish/start/", {"target": "nowhere"}, follow=True)
    assert "یکی از مقصدهای انتشار" in response.content.decode() and not StudioRun.objects.exists()
    _add_target(site_dir, "leaky", {"adapter": "same_server", "root": str(tmp_path / "w"), "token": "abc"})
    owner_client.post("/studio/publish/start/", {"target": "leaky"})
    run = StudioRun.objects.get()
    assert run.status == StudioRun.STATUS_FAILED and "looks like a secret" in run.log
    assert not (tmp_path / "w").exists()


def test_studio_target_is_added_only_for_the_run():
    from types import SimpleNamespace

    from wg_studio.publishing import add_studio_target, targets_from_data

    config = SimpleNamespace(settings={"deploy": {"targets": {"live": {"adapter": "same_server", "root": "/x"}}}})
    add_studio_target(config, {"WG_STUDIO_PUBLISH_DIR": "/srv/www/current"})
    assert config.settings["deploy"]["targets"]["this_server"] == {"adapter": "same_server", "root": "/srv/www/current"}
    assert list(targets_from_data({}, {})) == []
    assert targets_from_data({"deploy": {"targets": {"this_server": {"adapter": "x"}}}}, {"WG_STUDIO_PUBLISH_DIR": "/a"}) == {
        "this_server": {"adapter": "x"}
    }


# -- 3.8: backup ----------------------------------------------------------------


def _download_backup(client: Client):
    import io
    import zipfile

    response = client.post("/studio/backup/download/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"
    assert "attachment" in response["Content-Disposition"]
    return zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))


@pytest.mark.django_db
def test_backup_has_the_site_tree_and_the_database_but_no_secrets(site_dir, owner_client, tmp_path):
    _write_post(site_dir)
    (site_dir / "output").mkdir()
    (site_dir / "output" / "index.html").write_text("built", encoding="utf-8")
    (site_dir / ".env").write_text("DJANGO_SECRET_KEY=x", encoding="utf-8")
    (site_dir / ".git").mkdir()
    (site_dir / ".git" / "config").write_text("[core]", encoding="utf-8")
    (site_dir / "source" / "blog" / "img.png").write_bytes(b"\x89PNG")
    _product()
    assert owner_client.get("/studio/backup/download/").status_code == 405
    archive = _download_backup(owner_client)
    names = set(archive.namelist())
    assert {"site/config.yaml", "site/source/index.md", "site/source/blog/hello.md", "site/source/blog/img.png"} <= names
    assert {"database.json", "manifest.json", "RESTORE.txt"} <= names
    assert not any(n.startswith(("site/output/", "site/.git/")) or n.endswith(".env") for n in names)
    database = json.loads(archive.read("database.json"))
    models = {row["model"] for row in database}
    assert {"auth.user", "runtime.product", "runtime.inventoryitem"} <= models
    assert "contenttypes.contenttype" not in models
    manifest = json.loads(archive.read("manifest.json"))
    assert manifest["site_name"] == "Tea House" and manifest["site_files"] == 4


@pytest.mark.django_db
def test_backup_restores_into_an_empty_database(site_dir, owner_client, tmp_path):
    from django.contrib.auth import get_user_model
    from wg_runtime.runtime.models import Product

    _product()
    archive = _download_backup(owner_client)
    dump = tmp_path / "database.json"
    dump.write_bytes(archive.read("database.json"))
    Product.objects.all().delete()
    get_user_model().objects.all().delete()
    call_command("loaddata", str(dump), verbosity=0)
    assert Product.objects.get().variants.get().inventory.available_quantity == 5
    assert is_owner(get_user_model().objects.get(username="owner"))


@pytest.mark.django_db
def test_backup_needs_the_owner(site_dir):
    assert Client().post("/studio/backup/download/").status_code == 302


# -- delete: pages, posts and theme overrides go to the trash --------------------


@pytest.mark.django_db
def test_deleting_a_post_asks_first_then_moves_it_to_the_trash(site_dir, owner_client, tmp_path):
    post = _write_post(site_dir)
    rel = post.relative_to(site_dir).as_posix()
    page = owner_client.get(f"/studio/content/delete/?file={rel}")
    assert page.status_code == 200 and post.is_file()
    assert "csrfmiddlewaretoken" in page.content.decode()
    response = owner_client.post("/studio/content/delete/", {"file": rel})
    assert response.status_code == 302 and not post.exists()
    folders = list((tmp_path / "studio-data" / "trash").iterdir())
    assert len(folders) == 1
    meta = json.loads((folders[0] / "item.json").read_text(encoding="utf-8"))
    assert meta["rel"] == rel and meta["kind"] == "content" and meta["deleted_by"] == "owner"
    listing = owner_client.get("/studio/trash/").content.decode()
    assert rel in listing


@pytest.mark.django_db
def test_trash_items_can_be_put_back_but_never_over_a_new_file(site_dir, owner_client):
    post = _write_post(site_dir)
    original = post.read_text(encoding="utf-8")
    rel = post.relative_to(site_dir).as_posix()
    owner_client.post("/studio/content/delete/", {"file": rel})
    item = owner_client.get("/studio/trash/").context["rows"][0]["item"]
    post.write_text("---\ntitle: New\n---\n", encoding="utf-8")
    response = owner_client.post(f"/studio/trash/{item.id}/restore/", follow=True)
    assert "همین نام" in response.content.decode()
    assert post.read_text(encoding="utf-8").startswith("---\ntitle: New")
    post.unlink()
    owner_client.post(f"/studio/trash/{item.id}/restore/")
    assert post.read_text(encoding="utf-8") == original
    assert owner_client.get("/studio/trash/").context["rows"] == []


@pytest.mark.django_db
def test_purging_a_trash_item_asks_first(site_dir, owner_client):
    post = _write_post(site_dir)
    owner_client.post("/studio/content/delete/", {"file": post.relative_to(site_dir).as_posix()})
    item = owner_client.get("/studio/trash/").context["rows"][0]["item"]
    assert owner_client.get(f"/studio/trash/{item.id}/purge/").status_code == 200
    assert item.folder.is_dir()
    owner_client.post(f"/studio/trash/{item.id}/purge/")
    assert not item.folder.exists()
    assert owner_client.get(f"/studio/trash/{item.id}/purge/").status_code == 404
    assert owner_client.get("/studio/trash/not-an-id/purge/").status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("rel", ["config.yaml", "../outside.md", "source/blog/missing.md", "/etc/passwd.md"])
def test_only_existing_markdown_in_collections_can_be_deleted(site_dir, owner_client, rel):
    assert owner_client.post("/studio/content/delete/", {"file": rel}).status_code == 404
    assert (site_dir / "config.yaml").is_file()


@pytest.mark.django_db
def test_delete_and_trash_need_the_owner_and_a_post(site_dir, owner):
    post = _write_post(site_dir)
    rel = post.relative_to(site_dir).as_posix()
    client = Client()
    assert client.post("/studio/content/delete/", {"file": rel}).status_code == 302
    assert client.get("/studio/trash/").status_code == 302
    assert post.is_file()
    csrf = Client(enforce_csrf_checks=True)
    assert csrf.login(username="owner", password=PASSWORD)
    assert csrf.post("/studio/content/delete/", {"file": rel}).status_code == 403
    assert post.is_file()


@pytest.mark.django_db
def test_theme_overrides_can_be_moved_to_the_trash_and_back(site_dir, owner_client):
    info = _theme_page(owner_client).context["info"]
    target = next(rel for rel in info.ejectable() if rel.endswith(".html"))
    owner_client.post("/studio/theme/", {"action": "eject", "target": target})
    override = site_dir / "site-theme" / target
    assert override.is_file()
    assert owner_client.get(f"/studio/theme/override/delete/?file={target}").status_code == 200
    owner_client.post("/studio/theme/override/delete/", {"file": target})
    assert not override.exists()
    item = owner_client.get("/studio/trash/").context["rows"][0]["item"]
    assert item.kind == "theme" and item.rel == f"site-theme/{target}"
    owner_client.post(f"/studio/trash/{item.id}/restore/")
    assert override.is_file()
    assert owner_client.post("/studio/theme/override/delete/", {"file": "../config.yaml"}).status_code == 404


def test_trash_refuses_files_outside_the_site(site_dir, tmp_path):
    from wg_studio import trash
    from wg_studio.sitefiles import load_site_config

    outside = tmp_path / "outside.md"
    outside.write_text("x", encoding="utf-8")
    with pytest.raises(trash.TrashError):
        trash.move_to_trash(load_site_config(), outside, kind="content", actor="owner")
    with pytest.raises(ValueError):
        trash.move_to_trash(load_site_config(), outside, kind="other", actor="owner")
    assert outside.is_file()
    with pytest.raises(trash.TrashError):
        trash.get("../../etc")


# -- delete: products and variants (archived when an order uses them) ------------


@pytest.mark.django_db
def test_unused_product_is_deleted_after_asking(site_dir, owner_client):
    from wg_runtime.runtime.models import (
        AuditEvent,
        InventoryItem,
        Product,
        ProductVariant,
    )

    product, _variant, _item = _product()
    page = owner_client.get(f"/studio/products/{product.pk}/delete/")
    assert page.status_code == 200 and "حذف شود" in page.content.decode()
    assert Product.objects.exists()
    response = owner_client.post(f"/studio/products/{product.pk}/delete/")
    assert response.status_code == 302 and response["Location"] == "/studio/products/"
    assert not Product.objects.exists() and not ProductVariant.objects.exists() and not InventoryItem.objects.exists()
    event = AuditEvent.objects.get(action="studio.product_deleted")
    assert event.actor == "owner" and event.metadata["variants"][0]["sku"] == "LAMP-1"


@pytest.mark.django_db
def test_product_used_by_an_order_is_archived_not_deleted(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.models import AuditEvent, Product

    product = Product.objects.get()
    page = owner_client.get(f"/studio/products/{product.pk}/delete/").content.decode()
    assert "بایگانی شود" in page and "ردیف‌های سفارش که از آن استفاده می‌کنند: 1" in page
    owner_client.post(f"/studio/products/{product.pk}/delete/")
    product.refresh_from_db()
    assert not product.is_published and product.metadata["archived_by"] == "owner"
    assert manual_order.lines.get().variant.product == product
    assert AuditEvent.objects.filter(action="studio.product_archived").count() == 1
    listing = owner_client.get("/studio/products/")
    assert listing.context["rows"] == [] and listing.context["archived_count"] == 1
    assert owner_client.get("/studio/products/?archived=1").context["rows"][0]["product"] == product
    # an archived product cannot be published again by accident
    response = owner_client.post(
        f"/studio/products/{product.pk}/",
        {"name": product.name, "slug": product.slug, "description": "", "is_published": "on"},
    )
    assert response.status_code == 200 and response.context["form"].errors["is_published"]
    assert owner_client.get(f"/studio/products/{product.pk}/unarchive/").status_code == 405
    owner_client.post(f"/studio/products/{product.pk}/unarchive/")
    product.refresh_from_db()
    assert "archived_at" not in product.metadata and not product.is_published


@pytest.mark.django_db
def test_archived_variants_cannot_be_bought(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.integrations.services import (
        IntegrationResolutionError,
        resolve_checkout_lines,
    )
    from wg_runtime.runtime.models import ProductVariant

    variant = ProductVariant.objects.get()
    owner_client.post(f"/studio/variants/{variant.pk}/delete/")
    variant.refresh_from_db()
    assert variant.metadata["archived_at"] and not variant.is_published
    with pytest.raises(IntegrationResolutionError):
        resolve_checkout_lines([{"sku": "LAMP-1", "quantity": 1}])
    owner_client.post(f"/studio/variants/{variant.pk}/unarchive/")
    variant.refresh_from_db()
    assert "archived_at" not in variant.metadata


@pytest.mark.django_db
def test_unused_variant_is_deleted_and_reserved_stock_counts_as_in_use(site_dir, owner_client):
    from wg_runtime.runtime.models import ProductVariant

    product, variant, item = _product()
    second = ProductVariant.objects.create(product=product, sku="LAMP-2", label="White", price="1", currency="IRR")
    owner_client.post(f"/studio/variants/{second.pk}/delete/")
    assert not ProductVariant.objects.filter(pk=second.pk).exists()
    item.reserved_quantity = 1
    item.save()
    owner_client.post(f"/studio/variants/{variant.pk}/delete/")
    variant.refresh_from_db()
    assert variant.metadata["archived_at"]


@pytest.mark.django_db
def test_product_delete_needs_the_owner(site_dir, owner):
    from wg_runtime.runtime.models import Product

    product, _variant, _item = _product()
    assert Client().post(f"/studio/products/{product.pk}/delete/").status_code == 302
    csrf = Client(enforce_csrf_checks=True)
    csrf.login(username="owner", password=PASSWORD)
    assert csrf.post(f"/studio/products/{product.pk}/delete/").status_code == 403
    assert Product.objects.filter(pk=product.pk).exists()


@pytest.mark.django_db
def test_orders_cannot_be_deleted_from_the_studio(site_dir, owner_client, manual_order):
    from django.urls import NoReverseMatch, reverse

    with pytest.raises(NoReverseMatch):
        reverse("wg_studio:order_delete", args=[manual_order.order_id])
    response = owner_client.post(f"/studio/orders/{manual_order.order_id}/delete/")
    assert response.status_code in {404, 405}
    manual_order.refresh_from_db()


# -- reserved stock: corrected by the owner, guarded by open orders -------------


def _stock_post(client, variant, **values):
    data = {"action": "stock"}
    data.update({f"stock-{key}": str(value) for key, value in values.items()})
    return client.post(f"/studio/variants/{variant.pk}/", data)


@pytest.mark.django_db
def test_owner_can_correct_reserved_stock_with_a_history_entry(site_dir, owner_client):
    from wg_runtime.runtime.models import AuditEvent, InventoryAdjustment

    _product_obj, variant, item = _product(stock=5)
    item.reserved_quantity = 3
    item.save()
    response = _stock_post(
        owner_client, variant, available=5, expected=5, reserved=1, expected_reserved=3, reason="recount"
    )
    assert response.status_code == 302
    item.refresh_from_db()
    assert (item.available_quantity, item.reserved_quantity) == (5, 1)
    adjustment = InventoryAdjustment.objects.get()
    assert (adjustment.old_reserved_quantity, adjustment.new_reserved_quantity) == (3, 1)
    assert adjustment.delta_reserved_quantity == -2 and adjustment.reason == "recount"
    event = AuditEvent.objects.get(action="studio.inventory_adjust")
    assert event.metadata["delta_reserved_quantity"] == -2 and event.actor == "owner"
    page = owner_client.get(f"/studio/variants/{variant.pk}/").content.decode()
    assert "(-2)" in page


@pytest.mark.django_db
def test_reserved_stock_cannot_be_negative(site_dir, owner_client):
    _product_obj, variant, item = _product(stock=5)
    response = _stock_post(owner_client, variant, available=5, expected=5, reserved=-1, expected_reserved=0)
    assert response.status_code == 200 and response.context["stock"].errors["reserved"]
    item.refresh_from_db()
    assert item.reserved_quantity == 0


@pytest.mark.django_db
def test_reserved_below_open_orders_needs_explicit_confirmation(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.inventory import open_order_demand
    from wg_runtime.runtime.models import InventoryAdjustment, InventoryItem

    item = InventoryItem.objects.get()
    variant = item.variant
    assert open_order_demand(variant.pk) == 2  # the pending card-to-card order holds two lamps
    # checkout reserved them itself
    assert (item.available_quantity, item.reserved_quantity) == (3, 2)
    assert InventoryAdjustment.objects.get().metadata["source"] == "order"
    response = _stock_post(owner_client, variant, available=3, expected=3, reserved=1, expected_reserved=2)
    assert response.status_code == 200
    assert "سفارش‌های باز به ۲ عدد نیاز دارند" in response.content.decode()
    item.refresh_from_db()
    assert item.reserved_quantity == 2 and InventoryAdjustment.objects.count() == 1
    response = _stock_post(
        owner_client, variant, available=3, expected=3, reserved=1, expected_reserved=2,
        confirm_below_orders="on", reason="one lamp broke",
    )
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.reserved_quantity == 1
    adjustment = InventoryAdjustment.objects.latest("pk")
    assert adjustment.metadata["below_open_orders"] is True and adjustment.metadata["open_order_quantity"] == 2
    # raising it, or keeping it at what orders need, needs no confirmation
    assert _stock_post(owner_client, variant, available=3, expected=3, reserved=2, expected_reserved=1).status_code == 302


@pytest.mark.django_db
def test_closed_orders_do_not_count_as_open_demand(site_dir, owner_client, manual_order):
    from wg_runtime.runtime.inventory import open_order_demand
    from wg_runtime.runtime.models import Order

    variant = manual_order.lines.get().variant
    Order.objects.filter(pk=manual_order.pk).update(status=Order.STATUS_CANCELLED)
    assert open_order_demand(variant.pk) == 0


@pytest.mark.django_db
def test_reserved_stock_is_not_overwritten_after_it_changed(site_dir, owner_client):
    from wg_runtime.runtime.models import InventoryAdjustment

    _product_obj, variant, item = _product(stock=5)
    item.reserved_quantity = 4  # changed after the page was opened with 0
    item.save()
    response = _stock_post(owner_client, variant, available=5, expected=5, reserved=0, expected_reserved=0)
    assert response.status_code == 302
    item.refresh_from_db()
    assert item.reserved_quantity == 4 and not InventoryAdjustment.objects.exists()


@pytest.mark.django_db
def test_set_stock_checks_its_numbers(owner):
    from wg_runtime.runtime.inventory import set_stock

    _product_obj, _variant, item = _product(stock=1)
    with pytest.raises(ValueError):
        set_stock(item.pk, available=None, reserved=-1, actor="cli")
    with pytest.raises(ValueError):
        set_stock(item.pk, available=-1, actor="cli")
    updated = set_stock(item.pk, available=None, reserved=3, actor="cli", source="test", action="t")
    assert (updated.available_quantity, updated.reserved_quantity) == (1, 3)


# -- settings saves keep YAML comments and formatting ---------------------------

COMMENTED_CONFIG = """\
# Tea House site configuration (edited by hand and by the studio)
version: 2

site:
  name: "Tea House"   # shown in the header
  language: fa        # fa or en
  base_url: 'https://example.com'

content:
  source_directory: ./source
  collections:
    # posts first
    blog:
      path: ./source/blog
      type: blog
      model: post
      route: {prefix: blog}
      layout: document
    pages:
      path: ./source
      type: page
      model: page
      route: {prefix: ''}

theme:
  name: minimal-blog  # the default theme

build:
  output_directory: ./output
  asset_dirs: []

extensions:
  enabled:
    - CollectionIndexerPlugin   # listings
    - SitemapPlugin
"""


@pytest.mark.django_db
def test_site_settings_keep_comments_and_formatting(site_dir, owner_client, tmp_path):
    config = site_dir / "config.yaml"
    config.write_text(COMMENTED_CONFIG, encoding="utf-8")
    response = owner_client.post(
        "/studio/theme/",
        {"action": "site", "name": "Tea House", "language": "fa", "direction": "auto",
         "currency_display": "toman", "theme": "sunlit-notes"},
    )
    assert response.status_code == 302
    after = config.read_text(encoding="utf-8")
    expected = COMMENTED_CONFIG.replace(
        "  base_url: 'https://example.com'\n",
        "  base_url: 'https://example.com'\n  currency_display: toman\n",
    ).replace("  name: minimal-blog  # the default theme", "  name: sunlit-notes  # the default theme")
    assert after == expected
    backups = list((tmp_path / "studio-data" / "backups").glob("config.yaml.*"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == COMMENTED_CONFIG


@pytest.mark.django_db
def test_changing_a_value_keeps_its_comment(site_dir, owner_client):
    config = site_dir / "config.yaml"
    config.write_text(COMMENTED_CONFIG, encoding="utf-8")
    owner_client.post(
        "/studio/theme/",
        {"action": "site", "name": "چای‌خانه", "language": "fa", "direction": "auto",
         "currency_display": "auto", "theme": "minimal-blog"},
    )
    after = config.read_text(encoding="utf-8")
    assert "# shown in the header" in after and "چای‌خانه" in after
    changed = [
        (old, new) for old, new in zip(COMMENTED_CONFIG.splitlines(), after.splitlines(), strict=True) if old != new
    ]
    assert len(changed) == 1 and changed[0][0].startswith('  name: "Tea House"')  # "auto" adds no line
    assert yaml.safe_load(after)["site"]["name"] == "چای‌خانه"


@pytest.mark.django_db
def test_theme_settings_keep_comments_and_untouched_tokens(site_dir, owner_client):
    settings_file = site_dir / "theme.settings.yaml"
    settings_file.write_text(
        "# my theme tweaks\npreset: default\ntokens:\n  colors:\n    accent: '#123456'  # brand color\n",
        encoding="utf-8",
    )
    form = _theme_page(owner_client).context["tokens_form"]
    data = {name: form[name].value() for name in form.fields}
    assert data["token__colors__accent"] == "#123456"
    data.update(action="tokens", token__radius__card="4px")
    owner_client.post("/studio/theme/", data)
    text = settings_file.read_text(encoding="utf-8")
    assert text.startswith("# my theme tweaks\npreset: default\ntokens:\n  colors:\n    accent: '#123456'  # brand color\n")
    assert yaml.safe_load(text)["tokens"]["radius"] == {"card": "4px"}


@pytest.mark.django_db
def test_unreadable_theme_settings_are_not_overwritten(site_dir, owner_client):
    settings_file = site_dir / "theme.settings.yaml"
    settings_file.write_text("preset: default\n", encoding="utf-8")
    form = _theme_page(owner_client).context["tokens_form"]
    data = {name: form[name].value() for name in form.fields}
    settings_file.write_text("- just\n- a list\n", encoding="utf-8")
    data.update(action="tokens", token__radius__card="4px")
    response = owner_client.post("/studio/theme/", data, follow=True)
    assert "چیزی ذخیره نشد" in response.content.decode()
    assert settings_file.read_text(encoding="utf-8") == "- just\n- a list\n"


def test_yamledit_round_trip_keeps_the_file_byte_for_byte(tmp_path):
    from wg_studio import yamledit

    path = tmp_path / "config.yaml"
    path.write_text(COMMENTED_CONFIG, encoding="utf-8")
    handler, data = yamledit.load_for_edit(path)
    yamledit.set_value(data["site"], "name", "Tea House")  # same value: quotes kept
    assert yamledit.dump(handler, data) == COMMENTED_CONFIG
    empty_handler, empty = yamledit.load_for_edit(tmp_path / "missing.yaml")
    yamledit.section(empty, "site")["name"] = "x"
    assert yaml.safe_load(yamledit.dump(empty_handler, empty)) == {"site": {"name": "x"}}
    for text in ("a:\n- x\n- y   # flush list\nb:\n    c: 1\n", "k: v\n", "a:\n  b:\n      - 1\n"):
        path.write_text(text, encoding="utf-8")
        handler, data = yamledit.load_for_edit(path)
        assert yamledit.dump(handler, data) == text
    path.write_text("a: [unclosed\n", encoding="utf-8")
    with pytest.raises(yamledit.YamlEditError):
        yamledit.load_for_edit(path)


# -- the page/post editor keeps front matter comments and formatting ------------

COMMENTED_POST = """\
---
# Post settings (edited by hand too)
title: "Hello"   # the page title
slug: hello
summary:
tags:
  - tea        # main topic
  - "green"
image: './img/cup.png'
date: 2026-11-30  # first published
---

# Hello

First post.
"""


@pytest.mark.django_db
def test_editor_keeps_front_matter_comments_and_formatting(site_dir, owner_client):
    post = site_dir / "source" / "blog" / "hello.md"
    post.write_text(COMMENTED_POST, encoding="utf-8")
    data = _edit_form(owner_client, "source/blog/hello.md")
    data.update(body="# Hello\n\nSecond line.", action="save")
    assert owner_client.post(_edit_url("source/blog/hello.md"), data).status_code == 302
    text = post.read_text(encoding="utf-8")
    head = COMMENTED_POST.split("---\n\n", 1)[0]
    assert text == head + "---\n\n# Hello\n\nSecond line.\n"


@pytest.mark.django_db
def test_editor_changes_only_the_edited_keys(site_dir, owner_client):
    from core.content_files import split_front_matter

    post = site_dir / "source" / "blog" / "hello.md"
    post.write_text(COMMENTED_POST, encoding="utf-8")
    data = _edit_form(owner_client, "source/blog/hello.md")
    data.update(title="سلام دوباره", date="2026-12-04", draft="on", action="save")
    owner_client.post(_edit_url("source/blog/hello.md"), data)
    text = post.read_text(encoding="utf-8")
    assert "# Post settings (edited by hand too)" in text and "# the page title" in text
    assert "  - tea        # main topic\n" in text and "image: './img/cup.png'\n" in text
    assert "date: 2026-12-04  # first published\n" in text
    assert text.split("---\n")[1].rstrip().endswith("draft: true")
    meta, body = split_front_matter(text)
    assert meta["title"] == "سلام دوباره" and meta["draft"] is True and meta["summary"] is None
    assert body.startswith("# Hello")


@pytest.mark.django_db
def test_editor_drops_removed_keys_and_adds_new_ones(site_dir, owner_client):
    from core.content_files import split_front_matter

    post = site_dir / "source" / "blog" / "hello.md"
    post.write_text(COMMENTED_POST, encoding="utf-8")
    data = _edit_form(owner_client, "source/blog/hello.md")
    data.update(extra="tags:\n- tea\n- green\nauthor: Sara\n", action="save")
    owner_client.post(_edit_url("source/blog/hello.md"), data)
    text = post.read_text(encoding="utf-8")
    meta, _body = split_front_matter(text)
    assert "image" not in meta and meta["author"] == "Sara" and meta["tags"] == ["tea", "green"]
    assert "  - tea        # main topic\n" in text  # the unchanged list keeps its comment


def test_front_matter_that_cannot_be_kept_is_written_fresh():
    from wg_studio.content import compose_keeping_format

    fresh = compose_keeping_format("no front matter\n", {"title": "x"}, "body")
    assert fresh == "---\ntitle: x\n---\n\nbody\n"
    kept = compose_keeping_format("---\ntitle: x # c\n---\nold\n", {"title": "x"}, "new")
    assert kept == "---\ntitle: x # c\n---\n\nnew\n"


# -- 4.8: card-to-card details in the studio -----------------------------------


@pytest.fixture
def runtime_reads_site_config(site_dir, monkeypatch, settings):
    from wg_runtime.runtime.integrations import reset_runtime_integration_context_cache

    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    monkeypatch.setenv("WG_RUNTIME_CONFIG_PATH", str(site_dir / "config.yaml"))
    reset_runtime_integration_context_cache()
    yield site_dir
    reset_runtime_integration_context_cache()


@pytest.mark.django_db
def test_owner_sets_card_to_card_details_and_new_orders_show_them(runtime_reads_site_config, owner_client):
    import json

    from wg_runtime.runtime.models import AuditEvent

    site_dir = runtime_reads_site_config
    config_file = site_dir / "config.yaml"
    config_file.write_text("# my shop\n" + config_file.read_text(encoding="utf-8"), encoding="utf-8")
    page = owner_client.get("/studio/payments/").content.decode()
    assert "کارت‌به‌کارت" in page and "شمارهٔ کارت" in page
    bad = owner_client.post("/studio/payments/", {"card_number": "1234", "account_holder": "سارا"})
    assert "شمارهٔ کارت ۱۶ رقم دارد." in bad.content.decode()
    response = owner_client.post(
        "/studio/payments/",
        {"card_number": "۶۰۳۷ ۹۹۱۱ ۲۲۲۲ ۳۳۳۳", "account_holder": "سارا رضایی", "bank_name": "ملی",
         "instructions": "شمارهٔ سفارش را بنویسید.", "make_default": "on"},
    )
    assert response.status_code == 302
    text = config_file.read_text(encoding="utf-8")
    assert text.startswith("# my shop")  # comments kept
    saved = yaml.safe_load(text)["integrations"]["payments"]
    assert saved["default"] == "card_to_card"
    assert saved["providers"]["card_to_card"] == {
        "adapter": "commerce.payment.manual", "card_number": "6037-9911-2222-3333",
        "account_holder": "سارا رضایی", "bank_name": "ملی", "instructions": "شمارهٔ سفارش را بنویسید.",
    }
    assert AuditEvent.objects.filter(action="studio.payment_settings").exists()

    # the runtime notices the edited file: the next order shows the new card
    _product()
    order = Client().post(
        "/checkout/session",
        data=json.dumps({"status_url": "https://shop.example/order-status/",
                         "lines": [{"sku": "LAMP-1", "quantity": 1}]}),
        content_type="application/json",
    ).json()
    public = Client().get(f"/orders/{order['order_id']}").json()
    assert public["metadata"]["payment_instructions"]["card_number"] == "6037-9911-2222-3333"
    assert public["awaiting_seller_confirmation"] is True
    # the seller confirms it in the panel
    owner_client.post(f"/studio/orders/{order['order_id']}/action/", {"action": "confirm_payment"})
    assert Client().get(f"/orders/{order['order_id']}").json()["status"] == "paid"
