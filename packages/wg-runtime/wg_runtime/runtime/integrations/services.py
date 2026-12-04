from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, cast

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from wg_contracts.integrations import is_error_result

from wg_runtime.runtime.models import (
    Order,
    OrderLine,
    PaymentAttempt,
    ProductVariant,
    Refund,
)

from .context import IntegrationResolutionError, get_runtime_integration_context
from .outbox import enqueue_integration_event
from .state_machine import (
    InvalidTransitionError,
    can_transition,
    transition_order_status,
)


class OutOfStockCheckoutError(IntegrationResolutionError):
    """One or more SKUs have less stock available than the cart asks for."""

    def __init__(self, shortages: dict[str, int]) -> None:
        super().__init__(
            "Not enough stock for: " + ", ".join(f"{sku} ({left} left)" for sku, left in sorted(shortages.items()))
        )
        self.shortages = shortages


def normalize_amount(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def _normalize_payment_status(status: str, *, verified: bool) -> str:
    normalized = str(status).strip().lower()
    if normalized in {"paid", "success", "completed"} and verified:
        return PaymentAttempt.STATUS_PAID
    if normalized in {"cancelled", "canceled"}:
        return PaymentAttempt.STATUS_CANCELLED
    return PaymentAttempt.STATUS_FAILED


def _enqueue_order_created_events(order: Order) -> None:
    payload = {
        "event": "order_created",
        **_order_amounts(order),
        "order_id": order.order_id,
        "status": order.status,
        "total_amount": str(order.total_amount),
        "currency": order.currency,
        "provider": order.provider,
    }
    enqueue_integration_event(
        event_type="order_created",
        provider_domain="notifications",
        provider_name="",
        payload=payload,
        idempotency_key=f"order_created:{order.order_id}",
    )


def _order_amounts(order: Order) -> dict[str, str]:
    """The order's money breakdown for accounting and notifications."""
    return {
        "subtotal_amount": str(order.subtotal_amount),
        "discount_amount": str(order.discount_amount),
        "coupon_code": str(order.coupon_code or ""),
        "tax_amount": str(order.tax_amount),
        "shipping_amount": str(order.shipping_amount),
        "total_amount": str(order.total_amount),
    }


def _enqueue_payment_events(order: Order, payment_attempt: PaymentAttempt) -> None:
    base_payload = {
        **_order_amounts(order),
        "order_id": order.order_id,
        "payment_attempt_id": payment_attempt.attempt_id,
        "status": payment_attempt.status,
        "reference": payment_attempt.reference,
        "amount": str(payment_attempt.amount),
        "currency": payment_attempt.currency,
        "provider": payment_attempt.provider,
    }
    if payment_attempt.status == PaymentAttempt.STATUS_PAID:
        enqueue_integration_event(
            event_type="payment_succeeded",
            provider_domain="notifications",
            provider_name="",
            payload={"event": "payment_succeeded", **base_payload},
            idempotency_key=f"payment_succeeded:{order.order_id}:{payment_attempt.attempt_id}",
        )
        enqueue_integration_event(
            event_type="payment_succeeded",
            provider_domain="accounting",
            provider_name="",
            payload={"event": "payment_succeeded", **base_payload},
            idempotency_key=f"acct_payment_succeeded:{order.order_id}:{payment_attempt.attempt_id}",
        )
        enqueue_integration_event(
            event_type="order_paid",
            provider_domain="shipping",
            provider_name="",
            payload={"event": "order_paid", **base_payload},
            idempotency_key=f"shipping_order_paid:{order.order_id}",
        )
        enqueue_integration_event(
            event_type="order_paid",
            provider_domain="accounting",
            provider_name="",
            payload={"event": "order_paid", **base_payload},
            idempotency_key=f"acct_order_paid:{order.order_id}",
        )
        return

    enqueue_integration_event(
        event_type="payment_failed",
        provider_domain="notifications",
        provider_name="",
        payload={"event": "payment_failed", **base_payload},
        idempotency_key=f"payment_failed:{order.order_id}:{payment_attempt.attempt_id}",
    )
    enqueue_integration_event(
        event_type="payment_failed",
        provider_domain="accounting",
        provider_name="",
        payload={"event": "payment_failed", **base_payload},
        idempotency_key=f"acct_payment_failed:{order.order_id}:{payment_attempt.attempt_id}",
    )


def enqueue_refund_events(refund: Refund, *, settled: bool = False) -> None:
    event_name = "refund_settled" if settled else "refund_created"
    payload = {
        "event": event_name,
        "refund_id": refund.refund_id,
        "order_id": refund.order.order_id,
        "payment_attempt_id": refund.payment_attempt.attempt_id if refund.payment_attempt else "",
        "amount": str(refund.amount),
        "currency": refund.currency,
        "status": refund.status,
    }
    enqueue_integration_event(
        event_type=event_name,
        provider_domain="accounting",
        provider_name="",
        payload=payload,
        idempotency_key=f"acct_{event_name}:{refund.refund_id}",
    )
    enqueue_integration_event(
        event_type=event_name,
        provider_domain="notifications",
        provider_name="",
        payload=payload,
        idempotency_key=f"notify_{event_name}:{refund.refund_id}",
    )


def resolve_checkout_lines(requested_lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Turn ``[{sku, quantity}]`` into priced lines using the catalog only.

    The storefront tells us WHAT and HOW MANY; the price, currency and title
    always come from :class:`ProductVariant`. Unknown or unpublished SKUs and
    mixed currencies are rejected. Lines for the same SKU (a cart that has an
    item twice) are merged into one.
    """
    merged: dict[str, int] = {}
    for line in requested_lines:
        sku = str(line["sku"])
        merged[sku] = merged.get(sku, 0) + int(line["quantity"])
    requested_lines = [{"sku": sku, "quantity": quantity} for sku, quantity in merged.items()]
    skus = list(merged)
    variants = {
        variant.sku: variant
        for variant in ProductVariant.objects.select_related("product").filter(
            sku__in=skus,
            is_published=True,
            product__is_published=True,
        )
    }
    missing = [sku for sku in skus if sku not in variants]
    if missing:
        raise IntegrationResolutionError(
            "Unknown or unavailable product SKU(s): " + ", ".join(sorted(missing))
        )

    priced: list[dict[str, Any]] = []
    for requested in requested_lines:
        variant = variants[str(requested["sku"])]
        quantity = int(requested["quantity"])
        if quantity < 1:
            raise IntegrationResolutionError("Quantity must be a positive integer.")
        unit_price = normalize_amount(variant.price)
        if unit_price < 0:
            raise IntegrationResolutionError(f"Variant '{variant.sku}' has a negative price.")
        title = variant.product.name
        if variant.label and variant.label != variant.product.name:
            title = f"{variant.product.name} - {variant.label}"
        priced.append(
            {
                "variant": variant,
                "sku": variant.sku,
                "title": title[:240],
                "quantity": quantity,
                "price": unit_price,
                "currency": variant.currency,
            }
        )

    currencies = {line["currency"] for line in priced}
    if len(currencies) != 1:
        raise IntegrationResolutionError(
            "All checkout lines must share one currency; got " + ", ".join(sorted(currencies))
        )
    return priced


def _adapter_lines(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Serializable view of server-priced lines for provider adapters."""
    return [
        {
            "sku": line["sku"],
            "title": line["title"],
            "quantity": line["quantity"],
            "price": str(line["price"]),
            "currency": line["currency"],
        }
        for line in lines
    ]


def checkout_subtotal(lines: list[dict[str, Any]]) -> Decimal:
    """The order subtotal from server-priced lines."""
    return sum(
        (normalize_amount(line["price"]) * int(line["quantity"]) for line in lines),
        Decimal("0.00"),
    )


def _calculate_totals_with_adapters(
    *,
    lines: list[dict[str, Any]],
    currency: str,
    discount_amount: Decimal = Decimal("0.00"),
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """``(subtotal, tax, shipping, total)``; tax and shipping see the discounted subtotal."""
    subtotal_amount = checkout_subtotal(lines)
    discounted = max(subtotal_amount - discount_amount, Decimal("0.00"))
    tax_amount = Decimal("0.00")
    shipping_amount = Decimal("0.00")
    total_amount = discounted
    adapter_lines = _adapter_lines(lines)

    context = get_runtime_integration_context()

    tax_adapter, tax_binding = context.resolve_adapter(domain="tax")
    if tax_adapter is not None and tax_binding is not None:
        tax_result = tax_adapter.calculate_totals(
            {
                "lines": adapter_lines,
                "currency": currency,
                "subtotal_amount": str(discounted),
            },
            dict(tax_binding.provider_config),
        )
        if isinstance(tax_result, dict) and not is_error_result(tax_result):
            tax_meta = dict(tax_result.get("metadata", {}) or {})
            tax_amount = max(normalize_amount(tax_meta.get("tax_amount", "0")), Decimal("0.00"))
            total_amount = normalize_amount(
                tax_meta.get("total_amount", discounted + tax_amount)
            )

    shipping_adapter, shipping_binding = context.resolve_adapter(domain="shipping")
    if shipping_adapter is not None and shipping_binding is not None:
        shipping_result = shipping_adapter.quote_shipping(
            {
                "lines": adapter_lines,
                "currency": currency,
                "subtotal_amount": str(discounted),
                "tax_amount": str(tax_amount),
            },
            dict(shipping_binding.provider_config),
        )
        if isinstance(shipping_result, dict) and not is_error_result(shipping_result):
            shipping_meta = dict(shipping_result.get("metadata", {}) or {})
            shipping_amount = max(
                normalize_amount(
                    shipping_meta.get("shipping_amount", shipping_meta.get("amount", "0"))
                ),
                Decimal("0.00"),
            )

    # Ensure final total reflects subtotal + tax + shipping unless tax adapter already provided total.
    recomputed_total = discounted + tax_amount + shipping_amount
    total_amount = max(total_amount, recomputed_total)
    return subtotal_amount, tax_amount, shipping_amount, total_amount


def create_checkout_order(
    *,
    request_base_url: str,
    validated_data: dict[str, Any],
) -> tuple[Order, PaymentAttempt, str]:
    lines = resolve_checkout_lines(list(validated_data.pop("lines")))
    success_url = validated_data.pop("success_url", "")
    failure_url = validated_data.pop("failure_url", "")
    status_url = validated_data.pop("status_url", "")
    metadata = dict(validated_data.pop("metadata", {}) or {})
    coupon_code = str(validated_data.pop("coupon", "") or "").strip()

    currency = str(lines[0]["currency"])
    # A coupon is checked against the server's own subtotal (raises CouponError).
    applied = None
    if coupon_code:
        from wg_runtime.runtime.coupons import check_coupon

        applied = check_coupon(coupon_code, subtotal=checkout_subtotal(lines), currency=currency)
    discount_amount = applied.discount if applied else Decimal("0.00")
    subtotal_amount, tax_amount, shipping_amount, total_amount = _calculate_totals_with_adapters(
        lines=lines,
        currency=currency,
        discount_amount=discount_amount,
    )

    context = get_runtime_integration_context()
    provider_override = str(validated_data.pop("provider", "")).strip()
    try:
        adapter, binding = context.resolve_adapter(domain="payments", provider_name=provider_override)
    except IntegrationResolutionError:
        adapter, binding = context.resolve_adapter(domain="payments", provider_name="")
    provider_name = binding.name if binding is not None else provider_override
    adapter_name = binding.adapter_name if binding is not None else ""
    if adapter is not None and getattr(adapter, "is_mock", False) and not _mock_payments_allowed():
        raise IntegrationResolutionError(
            f"Payment adapter '{adapter_name}' is a development mock and is disabled when "
            "DEBUG is off. Configure a real or manual payment provider "
            "(or set WG_ALLOW_MOCK_PAYMENTS=True for a demo)."
        )

    order_kwargs = {
        "subtotal_amount": subtotal_amount,
        "discount_amount": discount_amount,
        "coupon_code": applied.code if applied else "",
        "tax_amount": tax_amount,
        "shipping_amount": shipping_amount,
        "total_amount": total_amount,
        "success_url": success_url,
        "failure_url": failure_url,
        "status_url": status_url,
        "currency": currency,
        "provider": provider_name,
        "status": Order.STATUS_PENDING_PAYMENT,
        "metadata": {
            **metadata,
            "integration_provider": provider_name,
            "integration_adapter": adapter_name,
            **(
                {
                    "coupon": {
                        "code": applied.code,
                        "kind": applied.coupon.kind,
                        "value": str(applied.coupon.value),
                    }
                }
                if applied
                else {}
            ),
        },
    }
    from wg_runtime.runtime.inventory import OutOfStockError, reserve_order_stock

    # The order, its lines and the stock reservation commit together: when
    # any SKU has too little stock nothing is written.
    try:
        with transaction.atomic():
            if applied is not None:
                from wg_runtime.runtime.coupons import redeem_coupon

                redeem_coupon(applied)  # the last use cannot be taken twice
            order = Order.objects.create(**order_kwargs)
            for line in lines:
                OrderLine.objects.create(
                    order=order,
                    variant=line["variant"],
                    title=line["title"],
                    sku=line["sku"],
                    quantity=line["quantity"],
                    price=line["price"],
                    currency=line["currency"],
                )
            reserve_order_stock(order)
            payment_attempt = PaymentAttempt.objects.create(
                order=order,
                provider=provider_name,
                amount=order.total_amount,
                currency=order.currency,
                status=PaymentAttempt.STATUS_PENDING,
                metadata={"source": "checkout_session"},
            )
    except OutOfStockError as exc:
        raise OutOfStockCheckoutError(exc.shortages) from exc

    callback_url = f"{request_base_url.rstrip('/')}{reverse('payment-callback')}"
    gateway_url = callback_url
    if binding is not None:
        configured_gateway = str(binding.provider_config.get("gateway_url", "")).strip()
        if configured_gateway:
            gateway_url = configured_gateway
    redirect_url = f"{gateway_url}?order_id={order.order_id}"

    if adapter is not None and binding is not None:
        provider_cfg = dict(binding.provider_config)
        provider_cfg.setdefault("callback_url", callback_url)
        provider_cfg.setdefault("gateway_url", gateway_url)
        session_result = adapter.create_checkout_session(
            {
                "order_id": order.order_id,
                "amount": str(order.total_amount),
                "currency": order.currency,
                "lines": _adapter_lines(lines),
                "success_url": order.success_url,
                "failure_url": order.failure_url,
                "status_url": order.status_url,
            },
            provider_cfg,
        )
        if isinstance(session_result, dict) and not is_error_result(session_result):
            session_meta = dict(session_result.get("metadata", {}) or {})
            redirect_url = str(session_meta.get("redirect_url", redirect_url))
            payment_attempt.metadata = {
                **payment_attempt.metadata,
                "adapter_session": session_meta,
            }
            payment_attempt.save(update_fields=["metadata"])
            if adapter_requires_manual_confirmation(adapter):
                order.metadata = {
                    **order.metadata,
                    "payment_method": "manual",
                    "payment_instructions": dict(
                        session_meta.get("payment_instructions", {}) or {}
                    ),
                }
                order.save(update_fields=["metadata", "updated_at"])

    _enqueue_order_created_events(order)
    from wg_runtime.runtime.emails import ORDER_PLACED, queue_order_email

    queue_order_email(order, ORDER_PLACED)
    return order, payment_attempt, redirect_url


def resolve_payment_adapter(order: Order) -> tuple[Any, Any]:
    """Return ``(adapter, binding)`` for the provider an order was created with."""
    context = get_runtime_integration_context()
    try:
        return context.resolve_adapter(domain="payments", provider_name=order.provider)
    except IntegrationResolutionError:
        return context.resolve_adapter(domain="payments", provider_name="")


def adapter_verifies_with_provider(adapter: Any) -> bool:
    """True when the adapter confirms payments server-to-server with the PSP.

    Such adapters (a real gateway's ``verify`` API) do not need the shared-secret
    HMAC on the browser return; mocks and manual adapters do.
    """
    return bool(getattr(adapter, "verifies_with_provider", False))


def adapter_requires_manual_confirmation(adapter: Any) -> bool:
    """True for offline methods (card-to-card) that only staff can confirm."""
    return bool(getattr(adapter, "requires_manual_confirmation", False))


def _mock_payments_allowed() -> bool:
    return bool(getattr(settings, "WG_ALLOW_MOCK_PAYMENTS", False))


def _target_order_status(payment_status: str) -> str:
    if payment_status == PaymentAttempt.STATUS_PAID:
        return Order.STATUS_PAID
    if payment_status == PaymentAttempt.STATUS_CANCELLED:
        return Order.STATUS_CANCELLED
    return Order.STATUS_FAILED


def apply_payment_callback(
    *,
    order: Order,
    requested_status: str,
    reference: str,
    idempotency_key: str = "",
) -> tuple[Order, PaymentAttempt | None, bool]:
    """Apply a (already authenticated) payment result to an order.

    Runs in one transaction with the order row locked (``select_for_update``)
    so two concurrent callbacks cannot both transition the same order. Raises
    :class:`InvalidTransitionError` (-> HTTP 409) when the result does not fit
    the order's current status, e.g. ``paid -> failed``; nothing is written in
    that case. Returns ``(order, payment_attempt, duplicate)``.
    """
    normalized_status = str(requested_status).strip().lower()
    reference = str(reference or "").strip()
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)
        payment_idempotency_key = (
            idempotency_key.strip() or f"{order.order_id}:{normalized_status}:{reference}"
        )
        existing = order.payment_attempts.filter(
            event_idempotency_key=payment_idempotency_key
        ).first()
        if existing is not None:
            return order, existing, True

        adapter, binding = resolve_payment_adapter(order)
        if adapter_requires_manual_confirmation(adapter):
            raise IntegrationResolutionError(
                "This order uses a manual payment method; only the seller can confirm it."
            )
        verified = False
        provider_name = order.provider
        provider_cfg = dict(binding.provider_config) if binding is not None else {}
        if adapter is not None:
            verify_result = adapter.verify_callback(
                {
                    "order_id": order.order_id,
                    "status": requested_status,
                    "reference": reference,
                    "authority": reference,
                    "amount": str(order.total_amount),
                    "currency": order.currency,
                },
                provider_cfg,
            )
            if isinstance(verify_result, dict) and not is_error_result(verify_result):
                verify_meta = dict(verify_result.get("metadata", {}) or {})
                verified = bool(verify_meta.get("verified", False))
                verified_amount = verify_meta.get("amount")
                if verified_amount not in (None, "") and normalize_amount(
                    verified_amount
                ) != normalize_amount(order.total_amount):
                    verified = False
                reference = str(verify_result.get("reference") or reference)

        payment_status = _normalize_payment_status(normalized_status, verified=verified)
        target_status = _target_order_status(payment_status)

        if order.status == target_status:
            # Same outcome delivered twice under a different key: no new attempt,
            # no duplicate payment_succeeded events.
            latest = order.payment_attempts.filter(status=payment_status).first()
            return order, latest, True
        if not can_transition(order.status, target_status):
            raise InvalidTransitionError(order.status, target_status)

        payment_attempt = order.payment_attempts.create(
            provider=provider_name,
            reference=reference[:128],
            event_idempotency_key=payment_idempotency_key[:160],
            amount=order.total_amount,
            currency=order.currency,
            status=payment_status,
            metadata={
                "requested_status": normalized_status,
                "reference": reference,
                "idempotency_key": payment_idempotency_key,
                "verified": verified,
            },
        )
        transition_order_status(
            order=order,
            next_status=target_status,
            actor="runtime",
            reason={
                Order.STATUS_PAID: "payment_succeeded",
                Order.STATUS_CANCELLED: "payment_cancelled",
            }.get(target_status, "payment_failed"),
            metadata={"payment_attempt_id": payment_attempt.attempt_id},
        )
        _enqueue_payment_events(order, payment_attempt)

    order.refresh_from_db()
    return order, payment_attempt, False


def _locked_order(order: Order) -> Order:
    return cast(Order, Order.objects.select_for_update().get(pk=order.pk))


def confirm_manual_payment(
    *,
    order: Order,
    actor: str,
    reference: str = "",
    note: str = "",
) -> tuple[Order, PaymentAttempt]:
    """Seller confirms an offline (card-to-card) payment: pending -> paid.

    Only for orders whose payment adapter declares
    ``requires_manual_confirmation``. Runs atomically with the order locked,
    records who confirmed it, and emits the usual payment events.
    """
    with transaction.atomic():
        order = _locked_order(order)
        adapter, _ = resolve_payment_adapter(order)
        if not adapter_requires_manual_confirmation(adapter):
            raise IntegrationResolutionError(
                f"Order {order.order_id} does not use a manual payment method."
            )
        if order.status == Order.STATUS_PAID:
            raise InvalidTransitionError(order.status, Order.STATUS_PAID)
        if not can_transition(order.status, Order.STATUS_PAID):
            raise InvalidTransitionError(order.status, Order.STATUS_PAID)

        payment_attempt = order.payment_attempts.create(
            provider=order.provider,
            reference=str(reference or "")[:128],
            event_idempotency_key=f"manual_confirmation:{order.order_id}",
            amount=order.total_amount,
            currency=order.currency,
            status=PaymentAttempt.STATUS_PAID,
            metadata={
                "method": "manual",
                "confirmed_by": actor,
                "note": str(note or "")[:500],
                "verified": True,
            },
        )
        transition_order_status(
            order=order,
            next_status=Order.STATUS_PAID,
            actor=actor,
            reason="manual_payment_confirmed",
            metadata={"payment_attempt_id": payment_attempt.attempt_id, "note": note},
        )
        _enqueue_payment_events(order, payment_attempt)
    order.refresh_from_db()
    return order, payment_attempt


def cancel_unpaid_order(*, order: Order, actor: str, reason: str = "") -> Order:
    """Cancel an order that has not been paid. Never runs automatically."""
    with transaction.atomic():
        order = _locked_order(order)
        if order.status not in {
            Order.STATUS_DRAFT,
            Order.STATUS_PENDING_PAYMENT,
            Order.STATUS_FAILED,
        }:
            raise InvalidTransitionError(order.status, Order.STATUS_CANCELLED)
        transition_order_status(
            order=order,
            next_status=Order.STATUS_CANCELLED,
            actor=actor,
            reason=reason or "cancelled_by_staff",
        )
    order.refresh_from_db()
    return order


def mark_order_fulfilled(*, order: Order, actor: str, note: str = "") -> Order:
    """The seller sent or handed over a paid order: paid -> fulfilled."""
    with transaction.atomic():
        order = _locked_order(order)
        if order.status != Order.STATUS_PAID:
            raise InvalidTransitionError(order.status, Order.STATUS_FULFILLED)
        transition_order_status(
            order=order,
            next_status=Order.STATUS_FULFILLED,
            actor=actor,
            reason="fulfilled_by_seller",
            metadata={"note": str(note or "")[:500]},
        )
    order.refresh_from_db()
    return order
