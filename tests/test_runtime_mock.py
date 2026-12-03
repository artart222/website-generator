"""The stdlib dev mock (``wg runtime mock``) follows the real runtime's threat
model: SKU + quantity only, server-side prices, signed callbacks, redirect
allow-list."""

from __future__ import annotations

import json
import socket
from contextlib import contextmanager
from urllib import error, request
from urllib.parse import parse_qs, urlparse

import pytest

from wg_runtime.mock_server import run_mock_runtime_in_thread

CONFIG = """version: 2
site:
  base_url: http://127.0.0.1:8000
extensions:
  enabled:
    - wg-commerce
runtime:
  targets:
    - name: commerce-api
      type: fastapi_service
      public_base_url: http://127.0.0.1:{port}
  mock_catalog:
    - sku: COPPER-TRAY-01
      title: Copper Tea Tray
      price: "3290000"
      currency: IRR
integrations:
  payments:
    default: iran_gateway
    providers:
      iran_gateway:
        adapter: commerce.payment.ir.shaparak_like
        runtime_target: commerce-api
        currency: IRR
"""


class _NoRedirect(request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        fp.status = code
        fp.code = code
        return fp

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def mock_runtime(tmp_path):
    port = _free_port()
    config = tmp_path / "config.yaml"
    config.write_text(CONFIG.format(port=port), encoding="utf-8")
    with run_mock_runtime_in_thread(host="127.0.0.1", port=port, config_path=str(config)):
        yield f"http://127.0.0.1:{port}"


def _post(base, payload):
    req = request.Request(
        f"{base}/checkout/session",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=5) as response:
            return response.status, json.loads(response.read())
    except error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _get_json(url):
    with request.urlopen(url, timeout=5) as response:
        return json.loads(response.read())


def _no_redirect_get(url):
    return request.build_opener(_NoRedirect()).open(url, timeout=5)


def _checkout(base, **extra):
    return _post(base, {"lines": [{"sku": "COPPER-TRAY-01", "quantity": 2}], **extra})


def _approve_link(gateway_html: str) -> str:
    marker = 'class="button button--primary" href="'
    start = gateway_html.index(marker) + len(marker)
    return gateway_html[start : gateway_html.index('"', start)].replace("&amp;", "&")


def test_checkout_prices_from_mock_catalog_and_gateway_approval_pays(tmp_path):
    with mock_runtime(tmp_path) as base:
        status, data = _checkout(base)
        assert status == 200, data
        order_id = data["order_id"]
        html = request.urlopen(data["redirect_url"], timeout=5).read().decode()
        assert order_id in html and "6580000" in html

        response = _no_redirect_get(base + _approve_link(html))
        assert response.status == 302
        assert response.headers["Location"].startswith("http://127.0.0.1:8000/order-confirmed/")
        order = _get_json(f"{base}/orders/{order_id}")
        assert order["status"] == "paid"
        assert order["total_amount"] == "6580000"
        assert order["lines"][0]["price"] == "3290000"


def test_flat_sku_quantity_body_is_still_accepted(tmp_path):
    with mock_runtime(tmp_path) as base:
        status, _ = _post(base, {"sku": "COPPER-TRAY-01", "quantity": 1})
        assert status == 200


@pytest.mark.parametrize(
    "payload",
    [
        {"lines": [{"sku": "COPPER-TRAY-01", "quantity": 1, "price": "1"}]},
        {"lines": [{"sku": "COPPER-TRAY-01", "quantity": 1}], "total_amount": "1"},
        {"sku": "COPPER-TRAY-01", "quantity": 1, "price": "1"},
        {"lines": [{"sku": "COPPER-TRAY-01", "quantity": 1, "title": "x"}]},
        {"lines": [{"sku": "NOPE", "quantity": 1}]},
        {"lines": []},
    ],
)
def test_forged_or_unknown_lines_are_rejected(tmp_path, payload):
    with mock_runtime(tmp_path) as base:
        status, data = _post(base, payload)
        assert status == 400, data


@pytest.mark.parametrize("quantity", [0, -5, 1.5, "2", True, None, 101])
def test_invalid_quantity_is_rejected(tmp_path, quantity):
    with mock_runtime(tmp_path) as base:
        status, _ = _post(base, {"lines": [{"sku": "COPPER-TRAY-01", "quantity": quantity}]})
        assert status == 400


@pytest.mark.parametrize("field", ["success_url", "failure_url", "status_url"])
def test_redirects_outside_allowlist_are_rejected(tmp_path, field):
    with mock_runtime(tmp_path) as base:
        status, data = _checkout(base, **{field: "https://evil.example/ok"})
        assert status == 400
        assert field in data["detail"]


def test_unsigned_callback_cannot_mark_order_paid(tmp_path):
    with mock_runtime(tmp_path) as base:
        _, data = _checkout(base)
        order_id = data["order_id"]
        for query in (
            f"order_id={order_id}&status=paid&reference=x",
            f"order_id={order_id}&status=paid&reference=x&signature={'0' * 64}",
        ):
            response = _no_redirect_get(f"{base}/payments/callback?{query}")
            assert response.status == 302
            assert parse_qs(urlparse(response.headers["Location"]).query)["status"] == [
                "payment_pending"
            ]
        assert _get_json(f"{base}/orders/{order_id}")["status"] == "payment_pending"


def test_signature_cannot_be_reused_for_other_status_and_paid_is_final(tmp_path):
    with mock_runtime(tmp_path) as base:
        _, data = _checkout(base)
        order_id = data["order_id"]
        html = request.urlopen(data["redirect_url"], timeout=5).read().decode()
        link = _approve_link(html)
        tampered = link.replace("status=paid", "status=failed")
        _no_redirect_get(base + tampered)
        assert _get_json(f"{base}/orders/{order_id}")["status"] == "payment_pending"
        _no_redirect_get(base + link)
        assert _get_json(f"{base}/orders/{order_id}")["status"] == "paid"
        # A later signed "cancel" cannot undo a paid order.
        marker = 'class="button button--secondary" href="'
        start = html.index(marker) + len(marker)
        cancel_link = html[start : html.index('"', start)].replace("&amp;", "&")
        _no_redirect_get(base + cancel_link)
        assert _get_json(f"{base}/orders/{order_id}")["status"] == "paid"


def test_gateway_escapes_html_in_catalog_title(tmp_path):
    port = _free_port()
    config = tmp_path / "config.yaml"
    config.write_text(
        CONFIG.format(port=port).replace("Copper Tea Tray", "<script>alert(1)</script>"),
        encoding="utf-8",
    )
    with run_mock_runtime_in_thread(host="127.0.0.1", port=port, config_path=str(config)):
        base = f"http://127.0.0.1:{port}"
        _, data = _checkout(base)
        html = request.urlopen(data["redirect_url"], timeout=5).read().decode()
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_demo_config_catalog_loads_product_variants():
    from pathlib import Path

    from wg_runtime.mock_server import RuntimeContext

    repo = Path(__file__).resolve().parent.parent
    ctx = RuntimeContext(str(repo / "config.yaml"), "127.0.0.1", 8787)
    assert str(ctx.catalog["COPPER-TRAY-34"]["price"]) == "3290000"
    assert str(ctx.catalog["COPPER-TRAY-38"]["price"]) == "3590000"
