from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlparse, urlunparse

from wg_runtime.runtime.integrations.registry import (
    build_adapter_registry_for_providers,
    load_integrations_from_yaml_path,
    load_yaml_config,
)
from wg_runtime.runtime.redirects import is_allowed_redirect_url

logger = logging.getLogger(__name__)

MAX_QUANTITY = 100
MAX_LINES = 50
CLIENT_PRICING_FIELDS = frozenset(
    {"price", "unit_price", "amount", "subtotal", "subtotal_amount", "tax", "tax_amount",
     "shipping", "shipping_amount", "total", "total_amount", "discount", "discount_amount"}
)


class CheckoutRejected(Exception):
    """The checkout request violates the (dev mock) threat model -> HTTP 400."""

    def __init__(self, detail: dict[str, str]) -> None:
        super().__init__(str(detail))
        self.detail = detail


def _read_front_matter(path: Path) -> dict[str, Any]:
    import yaml

    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    try:
        meta = yaml.safe_load(text.split("---", 2)[1]) or {}
    except (yaml.YAMLError, IndexError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _iso_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class MockOrderStore:
    def __init__(self) -> None:
        self._orders: dict[str, dict[str, Any]] = {}
        self._lock = Lock()
        self._counter = 0

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._counter += 1
            order_id = f"ORD-{datetime.now(UTC):%Y%m%d%H%M%S}-{self._counter:04d}"
            order = {
                "order_id": order_id,
                "status": "payment_pending",
                "reference": "",
                "created_at": _iso_now(),
                "updated_at": _iso_now(),
                **deepcopy(payload),
            }
            self._orders[order_id] = order
            return deepcopy(order)

    def get(self, order_id: str) -> dict[str, Any] | None:
        with self._lock:
            order = self._orders.get(order_id)
            return deepcopy(order) if order else None

    def update(self, order_id: str, **updates: Any) -> dict[str, Any] | None:
        with self._lock:
            if order_id not in self._orders:
                return None
            self._orders[order_id].update(deepcopy(updates))
            self._orders[order_id]["updated_at"] = _iso_now()
            return deepcopy(self._orders[order_id])


class RuntimeContext:
    def __init__(self, config_path: str, host: str, port: int) -> None:
        self.config_path = config_path
        self.host = host
        self.port = port
        self.raw_config = load_yaml_config(config_path)
        self.integrations = load_integrations_from_yaml_path(config_path)
        self.adapter_registry = build_adapter_registry_for_providers()
        self.runtime_target = self._resolve_runtime_target()
        self.site_base_url = str(
            self.raw_config.get("site", {}).get("base_url", "http://127.0.0.1:8000")
            if isinstance(self.raw_config.get("site"), dict)
            else "http://127.0.0.1:8000"
        ).rstrip("/")
        self.public_base_url = (
            str(self.runtime_target.get("public_base_url", "")).rstrip("/")
            or f"http://{host}:{port}"
        )
        self.default_provider_name, self.provider_config = self._resolve_payment_provider()
        self.adapter_name = str(self.provider_config.get("adapter", ""))
        adapter_cls = self.adapter_registry.get(self.adapter_name)
        self.adapter = adapter_cls() if adapter_cls is not None else None
        # Per-process secret: only the mock gateway page can sign callbacks.
        self.callback_secret = secrets.token_bytes(32)
        self.catalog = self._load_catalog()

    def _resolve_runtime_target(self) -> dict[str, Any]:
        runtime_cfg = self.raw_config.get("runtime", {})
        targets = runtime_cfg.get("targets", []) if isinstance(runtime_cfg, dict) else []
        if isinstance(targets, list) and targets:
            first = targets[0]
            if isinstance(first, dict):
                return deepcopy(first)
        return {"name": "commerce-api", "type": "mock_runtime", "public_base_url": ""}

    def _resolve_payment_provider(self) -> tuple[str, dict[str, Any]]:
        payments_cfg = self.integrations.get("payments", {})
        if not isinstance(payments_cfg, dict):
            return "", {}
        providers = payments_cfg.get("providers", {})
        if not isinstance(providers, dict):
            return "", {}
        default_name = str(payments_cfg.get("default", "")).strip()
        provider_cfg = providers.get(default_name, {}) if default_name else {}
        if not isinstance(provider_cfg, dict):
            provider_cfg = {}
        return default_name, deepcopy(provider_cfg)

    def get_store_config(self) -> dict[str, Any]:
        store_config = deepcopy(self.provider_config)
        store_config["callback_url"] = f"{self.public_base_url}/payments/callback"
        store_config["gateway_url"] = f"{self.public_base_url}/gateway/mock"
        return store_config

    # -- catalog / policy ---------------------------------------------------

    def _load_catalog(self) -> dict[str, dict[str, Any]]:
        """SKU -> {title, price, currency} from the dev mock's OWN product data.

        Sources: ``runtime.mock_catalog`` (inline list) and the Markdown
        front matter of product collections in the config (variants may carry
        their own ``sku``/``price``). Client-sent prices are never used.
        """
        catalog: dict[str, dict[str, Any]] = {}

        def add(sku: Any, title: Any, price: Any, currency: Any, label: Any = "") -> None:
            sku = str(sku or "").strip()
            try:
                amount = Decimal(str(price))
            except (InvalidOperation, ValueError):
                return
            if sku and amount >= 0:
                name = f"{title} - {label}" if label else str(title)
                catalog[sku] = {
                    "title": name,
                    "price": amount,
                    "currency": str(currency or "IRR"),
                }

        runtime_cfg = self.raw_config.get("runtime", {})
        inline = runtime_cfg.get("mock_catalog", []) if isinstance(runtime_cfg, dict) else []
        for item in inline if isinstance(inline, list) else []:
            if isinstance(item, dict):
                add(item.get("sku"), item.get("title", item.get("sku")), item.get("price"), item.get("currency"))

        base_dir = Path(self.config_path).resolve().parent
        content = self.raw_config.get("content", {})
        collections = content.get("collections", {}) if isinstance(content, dict) else {}
        for cfg in collections.values() if isinstance(collections, dict) else []:
            if not isinstance(cfg, dict) or cfg.get("type") != "product" or not cfg.get("path"):
                continue
            for md_file in sorted((base_dir / str(cfg["path"])).glob("*.md")):
                meta = _read_front_matter(md_file)
                title = meta.get("title", md_file.stem)
                currency = meta.get("currency", "IRR")
                variants = meta.get("variants") or []
                for variant in variants if isinstance(variants, list) else []:
                    if isinstance(variant, dict):
                        add(
                            variant.get("sku"), title,
                            variant.get("price", meta.get("price")), currency, variant.get("label", ""),
                        )
                add(meta.get("sku"), title, meta.get("price"), currency)
        return catalog

    def _allowed_redirect_hosts(self) -> set[str]:
        hosts = {"localhost", "127.0.0.1"}
        for url in (self.site_base_url, self.public_base_url):
            host = urlparse(url).hostname
            if host:
                hosts.add(host.lower())
        runtime_cfg = self.raw_config.get("runtime", {})
        extra = runtime_cfg.get("mock_allowed_redirect_hosts", []) if isinstance(runtime_cfg, dict) else []
        hosts.update(str(h).strip().lower() for h in extra if str(h).strip()) if isinstance(extra, list) else None
        return hosts

    def sign(self, order_id: str, status: str, reference: str) -> str:
        message = f"{order_id}:{status}:{reference}".encode()
        return hmac.new(self.callback_secret, message, hashlib.sha256).hexdigest()

    def signature_is_valid(self, order_id: str, status: str, reference: str, signature: str) -> bool:
        return hmac.compare_digest(self.sign(order_id, status, reference), str(signature or ""))

    def create_checkout_session(
        self, order_input: dict[str, Any], order_store: MockOrderStore
    ) -> dict[str, Any]:
        """Create an order from ``lines: [{sku, quantity}]`` (or flat sku/quantity).

        Raises :class:`CheckoutRejected` for forged prices, bad quantities,
        unknown SKUs and redirect URLs outside the allow-list.
        """
        forbidden = sorted(CLIENT_PRICING_FIELDS.intersection(order_input))
        if forbidden:
            raise CheckoutRejected({f: "Prices are computed by the server." for f in forbidden})
        if str(order_input.get("coupon") or "").strip():
            # The mock has no coupons; the real runtime checks them (runtime.coupons).
            raise CheckoutRejected({"code": "invalid_coupon", "reason": "not_found"})

        raw_lines = order_input.get("lines")
        if raw_lines is None:
            raw_lines = [{"sku": order_input.get("sku"), "quantity": order_input.get("quantity", 1)}]
        if not isinstance(raw_lines, list) or not raw_lines or len(raw_lines) > MAX_LINES:
            raise CheckoutRejected({"lines": f"Provide 1 to {MAX_LINES} lines."})

        quantities: dict[str, int] = {}
        for raw in raw_lines:
            if not isinstance(raw, dict):
                raise CheckoutRejected({"lines": "Each line must be an object."})
            bad = sorted((CLIENT_PRICING_FIELDS & set(raw)) | (set(raw) - {"sku", "quantity"}))
            if bad:
                raise CheckoutRejected({f: "Not accepted; send only sku and quantity." for f in bad})
            sku = str(raw.get("sku") or "").strip()
            quantity = raw.get("quantity", 1)
            if not sku:
                raise CheckoutRejected({"sku": "Required."})
            if isinstance(quantity, bool) or not isinstance(quantity, int) or not 1 <= quantity <= MAX_QUANTITY:
                raise CheckoutRejected({"quantity": f"Must be an integer from 1 to {MAX_QUANTITY}."})
            quantities[sku] = quantities.get(sku, 0) + quantity
            if quantities[sku] > MAX_QUANTITY:
                raise CheckoutRejected({"quantity": f"Total per SKU is limited to {MAX_QUANTITY}."})

        unknown = sorted(sku for sku in quantities if sku not in self.catalog)
        if unknown:
            raise CheckoutRejected({"sku": "Unknown SKU(s): " + ", ".join(unknown)})
        currencies = {self.catalog[sku]["currency"] for sku in quantities}
        if len(currencies) != 1:
            raise CheckoutRejected({"lines": "All lines must share one currency."})

        urls: dict[str, str] = {}
        hosts = self._allowed_redirect_hosts()
        for key, default in (
            ("success_url", f"{self.site_base_url}/order-confirmed/"),
            ("failure_url", f"{self.site_base_url}/payment-not-completed/"),
            ("status_url", f"{self.site_base_url}/order-status/"),
        ):
            value = str(order_input.get(key) or default)
            if not is_allowed_redirect_url(value, hosts):
                raise CheckoutRejected({key: "Host is not allowed (mock allow-list)."})
            urls[key] = value

        lines = [
            {
                "sku": sku,
                "title": self.catalog[sku]["title"],
                "quantity": qty,
                "price": str(self.catalog[sku]["price"]),
                "currency": self.catalog[sku]["currency"],
            }
            for sku, qty in quantities.items()
        ]
        total = sum((self.catalog[sku]["price"] * qty for sku, qty in quantities.items()), Decimal(0))
        order = order_store.create(
            {
                "lines": lines,
                "title": ", ".join(line["title"] for line in lines),
                "sku": lines[0]["sku"],
                "quantity": sum(line["quantity"] for line in lines),
                "price": str(total),
                "total_amount": str(total),
                "currency": next(iter(currencies)),
                **urls,
                "provider": self.default_provider_name,
            }
        )

        store_config = self.get_store_config()
        if self.adapter is not None:
            session = self.adapter.create_checkout_session(order, store_config)
        else:
            session = {
                "method": "redirect",
                "gateway_url": store_config["gateway_url"],
                "callback_url": store_config["callback_url"],
            }

        redirect_url = f"{store_config['gateway_url']}?order_id={quote(order['order_id'])}"
        return {
            "order_id": order["order_id"],
            "status": order["status"],
            "redirect_url": redirect_url,
            "provider": self.adapter_name or self.default_provider_name,
            "session": session,
        }

    def verify_callback(
        self,
        order_id: str,
        callback_input: dict[str, Any],
        order_store: MockOrderStore,
    ) -> dict[str, Any] | None:
        order = order_store.get(order_id)
        if order is None:
            return None

        callback_status = str(callback_input.get("status", "")).strip().lower()
        reference = str(callback_input.get("reference", "")).strip()
        signed = self.signature_is_valid(
            order_id, callback_status, reference, str(callback_input.get("signature", ""))
        )
        # An unsigned/forged callback changes nothing (same as the real runtime).
        if not signed:
            return {**order, "ignored": True}
        # Only pending orders move; a repeated or conflicting result is ignored.
        if order.get("status") != "payment_pending":
            return {**order, "ignored": True}

        verified = callback_status == "paid"
        verification: dict[str, Any] = {"verified": verified, "reference": reference}
        if self.adapter is not None and callback_status == "paid":
            result = self.adapter.verify_callback(
                {"authority": reference, "reference": reference, "order_id": order_id},
                self.get_store_config(),
            )
            meta = result.get("metadata", {}) if isinstance(result, dict) else {}
            verified = bool(meta.get("verified")) and str(result.get("status", "")).lower() != "error"
            verification = {"verified": verified, "reference": reference}

        if callback_status == "paid" and verified:
            final_status = "paid"
        elif callback_status in {"cancelled", "canceled"}:
            final_status = "cancelled"
        else:
            final_status = "failed"

        return order_store.update(
            order_id, status=final_status, reference=reference, verification=verification
        )

    def get_public_order_status(
        self, order_id: str, order_store: MockOrderStore
    ) -> dict[str, Any] | None:
        order = order_store.get(order_id)
        if order is None:
            return None
        return {
            "order_id": order["order_id"],
            "status": order.get("status", "payment_pending"),
            "reference": order.get("reference", ""),
            "title": order.get("title", ""),
            "sku": order.get("sku", ""),
            "price": order.get("price", ""),
            "total_amount": order.get("total_amount", ""),
            "lines": order.get("lines", []),
            "currency": order.get("currency", ""),
            "quantity": order.get("quantity", 1),
            "provider": order.get("provider", self.default_provider_name),
            "updated_at": order.get("updated_at", ""),
        }


class MockRuntimeHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler_class,
        *,
        runtime_context: RuntimeContext,
    ) -> None:
        super().__init__(server_address, request_handler_class)
        self.runtime_context = runtime_context
        self.order_store = MockOrderStore()


class MockRuntimeRequestHandler(BaseHTTPRequestHandler):
    server: MockRuntimeHTTPServer

    def log_message(self, format: str, *args) -> None:
        logger.info("%s - %s", self.address_string(), format % args)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if parsed.path.startswith("/orders/"):
            order_id = parsed.path.rsplit("/", 1)[-1]
            payload = self.server.runtime_context.get_public_order_status(
                order_id, self.server.order_store
            )
            if payload is None:
                self._send_json(404, {"error": "order_not_found"})
                return
            self._send_json(200, payload)
            return
        if parsed.path == "/gateway/mock":
            self._handle_gateway_mock(parsed)
            return
        if parsed.path == "/payments/callback":
            self._handle_callback(parsed)
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/checkout/session":
            payload = self._read_json_body()
            try:
                session = self.server.runtime_context.create_checkout_session(
                    payload, self.server.order_store
                )
            except CheckoutRejected as exc:
                body: dict[str, Any] = {"error": "invalid_checkout", "detail": exc.detail}
                if exc.detail.get("code") == "invalid_coupon":
                    body.update(exc.detail)
                self._send_json(400, body)
                return
            self._send_json(200, session)
            return
        self._send_json(404, {"error": "not_found"})

    def _handle_gateway_mock(self, parsed) -> None:
        params = parse_qs(parsed.query)
        order_id = str(params.get("order_id", [""])[0])
        order = self.server.order_store.get(order_id)
        if order is None:
            self._send_html(404, "<h1>Order not found</h1>")
            return

        safe_order_id = escape(str(order["order_id"]))
        safe_title = escape(str(order["title"]))
        safe_quantity = escape(str(order["quantity"]))
        safe_currency = escape(str(order["currency"]))
        safe_price = escape(str(order["price"]))
        ctx = self.server.runtime_context
        oid = str(order["order_id"])
        paid_ref = f"MOCK-{oid}"
        paid_url = (
            f"/payments/callback?order_id={quote(oid)}&status=paid&reference={quote(paid_ref)}"
            f"&signature={ctx.sign(oid, 'paid', paid_ref)}"
        )
        cancel_url = (
            f"/payments/callback?order_id={quote(oid)}&status=cancelled"
            f"&signature={ctx.sign(oid, 'cancelled', '')}"
        )

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Mock Gateway</title>
  <style>
    body {{ margin: 0; background: #f4e5cf; color: #23180f; font-family: 'Segoe UI', sans-serif; }}
    .shell {{ width: min(100% - 2rem, 48rem); margin: 3rem auto; padding: 2rem; border-radius: 28px; background: #fff8ec; box-shadow: 0 22px 45px rgba(99, 58, 22, 0.12); }}
    h1 {{ margin-top: 0; font-family: Georgia, serif; font-size: 2.4rem; }}
    .meta {{ display: grid; gap: 0.45rem; margin-bottom: 1.5rem; }}
    .meta strong {{ display: inline-block; min-width: 7rem; }}
    .actions {{ display: flex; gap: 0.8rem; flex-wrap: wrap; margin-top: 1.5rem; }}
    .button {{ display: inline-flex; align-items: center; justify-content: center; padding: 0.9rem 1.2rem; border-radius: 999px; border: none; font-weight: 700; cursor: pointer; text-decoration: none; }}
    .button--primary {{ background: #b5531d; color: #fff7ed; }}
    .button--secondary {{ background: #efe2d0; color: #7a3d18; }}
    .hint {{ color: #6f5d4f; }}
  </style>
</head>
<body>
  <main class="shell">
    <p class="hint">Mock gateway screen</p>
    <h1>Approve or cancel this checkout</h1>
    <div class="meta">
      <div><strong>Order</strong> {safe_order_id}</div>
      <div><strong>Product</strong> {safe_title}</div>
      <div><strong>Quantity</strong> {safe_quantity}</div>
      <div><strong>Total</strong> {safe_currency} {safe_price}</div>
    </div>
    <div class="actions">
      <a class="button button--primary" href="{escape(paid_url)}">Approve payment</a>
      <a class="button button--secondary" href="{escape(cancel_url)}">Cancel payment</a>
    </div>
  </main>
</body>
</html>"""
        self._send_html(200, html)

    def _handle_callback(self, parsed) -> None:
        params = parse_qs(parsed.query)
        order_id = str(params.get("order_id", [""])[0])
        status = str(params.get("status", [""])[0])
        reference = str(params.get("reference", [""])[0])
        signature = str(params.get("signature", [""])[0])
        updated_order = self.server.runtime_context.verify_callback(
            order_id,
            {"status": status, "reference": reference, "signature": signature},
            self.server.order_store,
        )
        if updated_order is None:
            self._send_json(404, {"error": "order_not_found"})
            return

        # Destination was allow-listed at checkout; the status shown is the
        # order's real server-side status, never the query string's.
        if updated_order["status"] == "paid":
            destination = updated_order.get("success_url", "")
        elif updated_order["status"] == "payment_pending":
            destination = updated_order.get("status_url", "")
        else:
            destination = updated_order.get("failure_url", "")

        query = {"order_id": updated_order["order_id"], "status": updated_order["status"]}
        if updated_order.get("reference") and updated_order["status"] == "paid":
            query["reference"] = updated_order["reference"]
        parts = urlparse(destination)
        location = urlunparse(
            parts._replace(query="&".join(filter(None, [parts.query, urlencode(query)])))
        )
        self.send_response(302)
        self.send_header("Location", location)
        self._send_cors_headers()
        self.end_headers()

    def _read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(content_length).decode("utf-8") if content_length else "{}"
        try:
            payload = json.loads(body or "{}")
        except json.JSONDecodeError:
            payload = {}
        return payload if isinstance(payload, dict) else {}

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status_code)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status_code: int, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status_code)
        self._send_cors_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")


def create_server(
    host: str = "127.0.0.1",
    port: int = 8787,
    *,
    config_path: str = "config.yaml",
) -> MockRuntimeHTTPServer:
    runtime_context = RuntimeContext(config_path, host, port)
    return MockRuntimeHTTPServer(
        (host, port), MockRuntimeRequestHandler, runtime_context=runtime_context
    )


def serve_mock_runtime(
    host: str = "127.0.0.1",
    port: int = 8787,
    *,
    config_path: str = "config.yaml",
) -> None:
    server = create_server(host, port, config_path=config_path)
    logger.info("Mock runtime listening on http://%s:%s", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Stopping mock runtime.")
    finally:
        server.server_close()


@contextmanager
def run_mock_runtime_in_thread(
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    config_path: str = "config.yaml",
):
    server = create_server(host, port, config_path=config_path)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, thread
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
