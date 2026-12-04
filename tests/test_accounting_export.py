"""The accounting export is private: never inside the published output (item 4.10)."""

from __future__ import annotations

import json

import pytest
from core.config import Config
from core.errors import ConfigError
from wg_commerce.extension import JsonlAccountingExporterAdapter, accounting_export_path


def test_default_export_goes_to_the_runtime_data_dir_next_to_config(tmp_path, monkeypatch):
    monkeypatch.delenv("WG_RUNTIME_DATA_DIR", raising=False)
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE", raising=False)
    path = accounting_export_path({"base_dir": str(tmp_path), "public_output_dirs": ["./output"]})
    assert path == (tmp_path / "runtime-data" / "accounting" / "accounting-export.jsonl").resolve()


def test_runtime_data_dir_and_explicit_file_from_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("WG_RUNTIME_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE", raising=False)
    assert accounting_export_path({}) == (tmp_path / "data" / "accounting" / "accounting-export.jsonl").resolve()
    monkeypatch.setenv("WG_ACCOUNTING_EXPORT_FILE", str(tmp_path / "books" / "orders.jsonl"))
    assert accounting_export_path({"output_file": "./elsewhere.jsonl"}) == (tmp_path / "books" / "orders.jsonl").resolve()


@pytest.mark.parametrize("output_file", ["./output/runtime/accounting-export.jsonl", "output/x.jsonl", "./site/../output/a"])
def test_export_into_the_published_output_is_refused(tmp_path, monkeypatch, output_file):
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE", raising=False)
    config = {"base_dir": str(tmp_path), "public_output_dirs": ["./output"], "output_file": output_file}
    result = JsonlAccountingExporterAdapter().export_record({"order_id": "o1"}, config)
    assert result["status"] == "error" and result["error"]["code"] == "export_path_is_public"
    assert not (tmp_path / "output").exists()


def test_export_appends_json_lines_outside_the_output(tmp_path, monkeypatch):
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE", raising=False)
    monkeypatch.setenv("WG_RUNTIME_DATA_DIR", str(tmp_path / "data"))
    adapter = JsonlAccountingExporterAdapter()
    config = {"base_dir": str(tmp_path), "public_output_dirs": ["./output"]}
    adapter.export_record({"order_id": "o1", "total": "100"}, config)
    adapter.export_record({"order_id": "o2", "total": "200"}, config)
    lines = (tmp_path / "data" / "accounting" / "accounting-export.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["order_id"] for line in lines] == ["o1", "o2"]


def test_config_with_an_export_inside_the_build_output_does_not_load(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "version: 2\n"
        "build:\n  output_directory: ./public\n"
        "integrations:\n  accounting:\n    default: books\n    providers:\n"
        "      books:\n        adapter: commerce.accounting.jsonl_exporter\n"
        "        output_file: ./public/books.jsonl\n",
        encoding="utf-8",
    )
    config = Config()
    with pytest.raises(ConfigError, match="published"):
        config.load(tmp_path / "config.yaml")
        config.validate()


@pytest.mark.django_db
def test_a_paid_order_is_exported_privately_and_the_build_output_has_no_financial_file(
    tmp_path, monkeypatch, settings, jwt_client
):
    from django.test import Client
    from wg_runtime.runtime.models import (
        IntegrationOutboxEvent,
        Product,
        ProductVariant,
    )

    site = tmp_path / "site"
    site.mkdir()
    (site / "config.yaml").write_text(
        "version: 2\n"
        "build:\n  output_directory: ./output\n"
        "integrations:\n"
        "  payments:\n    default: card_to_card\n    providers:\n"
        "      card_to_card:\n        adapter: commerce.payment.manual\n"
        "  accounting:\n    default: books\n    providers:\n"
        "      books:\n        adapter: commerce.accounting.jsonl_exporter\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("WG_RUNTIME_CONFIG_PATH", str(site / "config.yaml"))
    monkeypatch.delenv("WG_RUNTIME_DATA_DIR", raising=False)
    monkeypatch.delenv("WG_ACCOUNTING_EXPORT_FILE", raising=False)
    settings.WG_ALLOWED_REDIRECT_HOSTS = ["shop.example"]
    product = Product.objects.create(name="Tray", slug="tray")
    ProductVariant.objects.create(product=product, sku="TRAY", label="", price="1000", currency="IRR")
    order_id = Client().post(
        "/checkout/session",
        data=json.dumps({"status_url": "https://shop.example/s/", "lines": [{"sku": "TRAY", "quantity": 1}]}),
        content_type="application/json",
    ).json()["order_id"]
    jwt_client.post(f"/staff/orders/{order_id}/confirm-payment")
    from wg_runtime.runtime.integrations.outbox import process_outbox_event

    events = IntegrationOutboxEvent.objects.filter(provider_domain="accounting")
    assert events.exists()
    for event in events:  # what the worker does (on_commit does not fire in test transactions)
        process_outbox_event(event.id)
    assert {event.status for event in events.all()} == {"succeeded"}, list(events.values("status", "last_error"))
    export = site / "runtime-data" / "accounting" / "accounting-export.jsonl"
    assert export.exists() and order_id in export.read_text(encoding="utf-8")
    assert not (site / "output").exists()
