from __future__ import annotations

import json
import logging
import os
from abc import ABC, abstractmethod
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from wg_contracts.extension import BaseExtension
from wg_contracts.integrations import (
    AdapterResult,
    error_result,
    ok_result,
)

COMMERCE_MODELS = {
    "product": {
        "fields": {
            "sku": {"type": "string", "required": True},
            "price": {"type": "number", "required": True},
            "price_compare_at": {"type": "number", "default": None},
            "currency": {"type": "string", "default": "IRR"},
            "availability": {"type": "string", "default": "in_stock"},
            "badge": {"type": "string", "default": ""},
            "images": {"type": "list", "items_type": "string", "default": []},
            "variants": {"type": "list", "items_type": "object", "default": []},
            "variant_name": {"type": "string", "default": "Edition"},
            "attributes": {"type": "object", "default": {}},
            "highlights": {"type": "list", "items_type": "string", "default": []},
            "shipping_note": {"type": "string", "default": ""},
            "lead_time": {"type": "string", "default": ""},
            "payment_methods": {"type": "list", "items_type": "string", "default": []},
            "checkout_provider": {"type": "string", "default": ""},
            "tax_class": {"type": "string", "default": ""},
            "shipping_class": {"type": "string", "default": ""},
        }
    },
    "category": {
        "fields": {
            "layout": {"type": "string", "default": "collection"},
        }
    },
}


class CommercePaymentAdapter(ABC):
    name = ""

    @abstractmethod
    def create_checkout_session(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        raise NotImplementedError

    @abstractmethod
    def verify_callback(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        raise NotImplementedError

    @abstractmethod
    def get_public_order_status(
        self, order_id: str, provider_config: dict[str, Any]
    ) -> AdapterResult:
        raise NotImplementedError

    @abstractmethod
    def supports_currency(self, currency_code: str) -> bool:
        raise NotImplementedError


class ShaparakLikePaymentAdapter(CommercePaymentAdapter):
    """MOCK gateway for local development and demos. NOT a real payment.

    It does not talk to any bank or PSP: ``verify_callback`` "verifies" any
    non-empty reference. The runtime refuses mock adapters when DEBUG is off
    (unless ``WG_ALLOW_MOCK_PAYMENTS`` is set) and still requires signed
    callbacks. A real Shaparak/PSP integration must be a new adapter with
    ``verifies_with_provider = True`` that calls the provider's verify API.
    """

    name = "commerce.payment.ir.shaparak_like"
    is_mock = True
    dev_only = True
    verifies_with_provider = False
    requires_manual_confirmation = False

    def create_checkout_session(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        callback_url = str(provider_config.get("callback_url", ""))
        gateway_url = str(provider_config.get("gateway_url", "/payments/redirect"))
        order_id = str(payload.get("order_id", ""))
        redirect_url = f"{gateway_url}?order_id={order_id}" if order_id else gateway_url
        return ok_result(
            provider=self.name,
            result_id=order_id,
            metadata={
                "method": "redirect",
                "mock": True,
                "gateway_url": gateway_url,
                "callback_url": callback_url,
                "redirect_url": redirect_url,
            },
        )

    def verify_callback(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        authority = str(payload.get("authority", payload.get("reference", ""))).strip()
        verified = bool(authority)
        if not verified:
            return error_result(
                provider=self.name,
                code="missing_authority",
                message="Missing authority/reference for callback verification.",
                retryable=False,
            )
        return ok_result(
            provider=self.name,
            reference=authority,
            metadata={"verified": True, "authority": authority, "mock": True},
        )

    def get_public_order_status(
        self, order_id: str, provider_config: dict[str, Any]
    ) -> AdapterResult:
        return ok_result(
            provider=self.name,
            result_id=order_id,
            metadata={"order_id": order_id, "status": "pending"},
        )

    def supports_currency(self, currency_code: str) -> bool:
        return str(currency_code).upper() in {"IRR", "IRT"}


class ManualPaymentAdapter(CommercePaymentAdapter):
    """Offline payment (card-to-card / bank transfer) confirmed by the seller.

    Checkout creates the order as ``pending_payment`` and sends the shopper to
    the storefront's status page, where the configured instructions (card
    number, account holder, ...) are shown. The shopper enters nothing. Only
    staff can mark the order paid (admin action or staff API); callbacks can
    never do it, and unpaid orders are never cancelled automatically.

    ``provider_config`` keys: ``instructions``, ``card_number``,
    ``account_holder``, ``bank_name`` (all optional, shown to the shopper).
    """

    name = "commerce.payment.manual"
    is_mock = False
    verifies_with_provider = False
    requires_manual_confirmation = True

    PUBLIC_INSTRUCTION_KEYS = ("instructions", "card_number", "account_holder", "bank_name")

    def create_checkout_session(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        order_id = str(payload.get("order_id", ""))
        destination = str(payload.get("status_url") or payload.get("success_url") or "")
        redirect_url = (
            _with_query(destination, {"order_id": order_id, "status": "pending_payment"})
            if destination
            else ""
        )
        instructions = {
            key: str(provider_config[key])
            for key in self.PUBLIC_INSTRUCTION_KEYS
            if provider_config.get(key)
        }
        metadata: dict[str, Any] = {
            "method": "manual",
            "requires_manual_confirmation": True,
            "payment_instructions": instructions,
            "amount": str(payload.get("amount", "")),
            "currency": str(payload.get("currency", "")),
        }
        if redirect_url:
            metadata["redirect_url"] = redirect_url
        return ok_result(provider=self.name, result_id=order_id, metadata=metadata)

    def verify_callback(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        return error_result(
            provider=self.name,
            code="manual_confirmation_required",
            message="Manual payments are confirmed by the seller, not by a callback.",
            retryable=False,
        )

    def get_public_order_status(
        self, order_id: str, provider_config: dict[str, Any]
    ) -> AdapterResult:
        return ok_result(
            provider=self.name,
            result_id=order_id,
            metadata={"order_id": order_id, "status": "pending_payment"},
        )

    def supports_currency(self, currency_code: str) -> bool:
        return True


def _with_query(url: str, params: dict[str, str]) -> str:
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    query.extend((key, value) for key, value in params.items() if value)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


class LocalConsoleNotificationAdapter:
    name = "commerce.notification.local_console"
    logger = logging.getLogger(__name__)

    def send_notification(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        destination = str(provider_config.get("destination", "console"))
        self.logger.info(
            "[notification:%s] %s",
            destination,
            json.dumps(payload, ensure_ascii=False),
        )
        return ok_result(
            provider=self.name,
            metadata={"destination": destination, "event": payload.get("event", "")},
        )


class FlatRateShippingAdapter:
    name = "commerce.shipping.flat_rate"

    def quote_shipping(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        flat_rate = Decimal(str(provider_config.get("flat_rate", "0")))
        currency = str(payload.get("currency", provider_config.get("currency", "USD")))
        return ok_result(
            provider=self.name,
            metadata={
                "shipping_amount": str(flat_rate.quantize(Decimal("0.01"))),
                "currency": currency,
                "quote_type": "flat_rate",
            },
        )

    def create_shipment(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        order_id = str(payload.get("order_id", "")).strip()
        if not order_id:
            return error_result(
                provider=self.name,
                code="missing_order_id",
                message="order_id is required to create shipment.",
                retryable=False,
            )
        tracking_prefix = str(provider_config.get("tracking_prefix", "TRK"))
        tracking_code = f"{tracking_prefix}-{order_id}"
        return ok_result(
            provider=self.name,
            reference=tracking_code,
            metadata={
                "order_id": order_id,
                "shipment_status": "created",
                "tracking_code": tracking_code,
                "tracking_url": f"/tracking/{tracking_code}",
            },
        )


ACCOUNTING_EXPORT_NAME = "accounting-export.jsonl"


def _inside(path: Path, directory: Path) -> bool:
    return path == directory or directory in path.parents


def accounting_export_path(provider_config: dict[str, Any]) -> Path:
    """Where the accounting export goes; never inside a published directory.

    ``WG_ACCOUNTING_EXPORT_FILE`` (environment) wins, then the provider's
    ``output_file``, else ``accounting/accounting-export.jsonl`` in the
    runtime's data directory (``WG_RUNTIME_DATA_DIR``, default
    ``./runtime-data`` next to ``config.yaml``). Relative paths are resolved
    against ``base_dir`` (the folder of ``config.yaml``, given by the
    runtime). Raises :class:`ValueError` when the file would land in one of
    ``public_output_dirs`` (the site's ``build.output_directory`` and the
    publish folder), because everything there is put on the public web.
    """
    base = Path(str(provider_config.get("base_dir") or ".")).expanduser()
    explicit = os.environ.get("WG_ACCOUNTING_EXPORT_FILE", "").strip() or str(
        provider_config.get("output_file") or ""
    ).strip()
    from wg_contracts.sites import current_site, site_subdir

    site = current_site()
    if explicit:
        path = Path(explicit).expanduser()
        if site is not None and os.environ.get("WG_ACCOUNTING_EXPORT_FILE", "").strip():
            # One file per site: orders.jsonl -> orders.<site>.jsonl
            path = path.with_name(f"{path.stem}.{site.key}{path.suffix}")
    else:
        env_dir = os.environ.get("WG_RUNTIME_DATA_DIR", "").strip()
        # A shared data folder gets a subfolder per site (sites/<key>/).
        data_dir = site_subdir(Path(env_dir).expanduser()) if env_dir else Path("runtime-data")
        path = data_dir / "accounting" / ACCOUNTING_EXPORT_NAME
    if not path.is_absolute():
        path = base / path
    resolved = path.resolve()
    for public in provider_config.get("public_output_dirs") or []:
        public_dir = Path(str(public)).expanduser()
        if not public_dir.is_absolute():
            public_dir = base / public_dir
        if _inside(resolved, public_dir.resolve()):
            raise ValueError(
                f"The accounting export '{resolved}' is inside the published folder "
                f"'{public_dir.resolve()}'. Financial records must stay private: set "
                "output_file (or WG_ACCOUNTING_EXPORT_FILE) to a path outside it."
            )
    return resolved


class JsonlAccountingExporterAdapter:
    """Appends one JSON line per order event to a private file (never the site output)."""

    name = "commerce.accounting.jsonl_exporter"

    def export_record(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        try:
            output_path = accounting_export_path(provider_config)
        except ValueError as exc:
            return error_result(
                provider=self.name, code="export_path_is_public", message=str(exc), retryable=False
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return ok_result(
            provider=self.name,
            metadata={"output_file": str(output_path), "exported": True},
        )


class SimpleVatTaxPricingAdapter:
    name = "commerce.tax.simple_vat"

    def calculate_totals(
        self, payload: dict[str, Any], provider_config: dict[str, Any]
    ) -> AdapterResult:
        subtotal = Decimal(str(payload.get("subtotal_amount", "0")))
        rate_percent = Decimal(str(provider_config.get("rate_percent", "0")))
        inclusive = bool(provider_config.get("inclusive", False))

        if rate_percent < 0:
            return error_result(
                provider=self.name,
                code="invalid_rate",
                message="Tax rate cannot be negative.",
                retryable=False,
            )

        if inclusive and rate_percent > 0:
            tax_amount = (subtotal * rate_percent) / (Decimal(100) + rate_percent)
            total_amount = subtotal
        else:
            tax_amount = (subtotal * rate_percent) / Decimal(100)
            total_amount = subtotal + tax_amount

        tax_amount = tax_amount.quantize(Decimal("0.01"))
        total_amount = total_amount.quantize(Decimal("0.01"))
        return ok_result(
            provider=self.name,
            metadata={
                "subtotal_amount": str(subtotal.quantize(Decimal("0.01"))),
                "tax_amount": str(tax_amount),
                "total_amount": str(total_amount),
                "rate_percent": str(rate_percent),
                "inclusive": inclusive,
            },
        )


class CommerceExtension(BaseExtension):
    name = "wg-commerce"

    def register_models(self, registry) -> None:
        registry.register_many(COMMERCE_MODELS, source=self.name)

    def register_plugins(self, registry) -> None:
        # Imported here: the plugin needs wg-core, the runtime adapters do not.
        from .site_plugin import CommercePlugin

        registry.register("CommercePlugin", CommercePlugin)

    def register_runtime_adapters(self, registry) -> None:
        registry.register(
            ShaparakLikePaymentAdapter.name,
            ShaparakLikePaymentAdapter,
            metadata={
                "kind": "payment_provider",
                "currencies": ["IRR", "IRT"],
                "checkout_flow": "redirect_with_callback",
                "mock": True,
                "dev_only": True,
            },
        )
        registry.register(
            ManualPaymentAdapter.name,
            ManualPaymentAdapter,
            metadata={
                "kind": "payment_provider",
                "currencies": [],
                "checkout_flow": "manual_confirmation",
            },
        )
        registry.register(
            LocalConsoleNotificationAdapter.name,
            LocalConsoleNotificationAdapter,
            metadata={
                "kind": "notification_provider",
                "channels": ["console"],
            },
        )
        registry.register(
            FlatRateShippingAdapter.name,
            FlatRateShippingAdapter,
            metadata={
                "kind": "shipping_provider",
                "quote_mode": "flat_rate",
            },
        )
        registry.register(
            JsonlAccountingExporterAdapter.name,
            JsonlAccountingExporterAdapter,
            metadata={
                "kind": "accounting_exporter",
                "format": "jsonl",
            },
        )
        registry.register(
            SimpleVatTaxPricingAdapter.name,
            SimpleVatTaxPricingAdapter,
            metadata={
                "kind": "tax_pricing_provider",
                "mode": "percentage",
            },
        )


def get_extension() -> CommerceExtension:
    return CommerceExtension()
