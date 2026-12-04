"""Coupons: validated and applied on the server only.

The storefront sends a code, never an amount. :func:`check_coupon` finds the
coupon and works out the discount from the server's own subtotal;
:func:`redeem_coupon` counts the use inside the checkout transaction (so two
shoppers can never both take the last use), and :func:`release_coupon` gives
the use back when the order is cancelled.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_DOWN, Decimal
from typing import Any

from django.db.models import F, Q
from django.utils import timezone

from .models import Coupon, Order

CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,39}$")
# Currencies without a minor unit in practice: discounts are whole amounts.
WHOLE_UNIT_CURRENCIES = {"IRR", "IRT"}

REASON_NOT_FOUND = "not_found"
REASON_INACTIVE = "inactive"
REASON_NOT_STARTED = "not_started"
REASON_EXPIRED = "expired"
REASON_USED_UP = "used_up"
REASON_BELOW_MINIMUM = "below_minimum"
REASON_CURRENCY = "currency_mismatch"

MESSAGES = {
    REASON_NOT_FOUND: "This coupon code does not exist.",
    REASON_INACTIVE: "This coupon is turned off.",
    REASON_NOT_STARTED: "This coupon is not valid yet.",
    REASON_EXPIRED: "This coupon has expired.",
    REASON_USED_UP: "This coupon has been used up.",
    REASON_BELOW_MINIMUM: "The order is below this coupon's minimum.",
    REASON_CURRENCY: "This coupon is for another currency.",
}


class CouponError(Exception):
    """A coupon that cannot be applied; ``reason`` is one of the REASON_* codes."""

    def __init__(self, reason: str, **details: Any) -> None:
        super().__init__(MESSAGES.get(reason, reason))
        self.reason = reason
        self.details = {key: str(value) for key, value in details.items()}


@dataclass(frozen=True)
class AppliedCoupon:
    coupon: Coupon
    discount: Decimal

    @property
    def code(self) -> str:
        return str(self.coupon.code)


def normalize_code(value: Any) -> str:
    """Upper-case Latin code; Persian/Arabic digits and full-width forms folded."""
    text = unicodedata.normalize("NFKC", str(value or "")).strip().upper()
    return "".join(
        str(unicodedata.digit(char)) if char.isdigit() and not char.isascii() else char
        for char in text
    )


def quantum(currency: str) -> Decimal:
    return Decimal(1) if str(currency).upper() in WHOLE_UNIT_CURRENCIES else Decimal("0.01")


def discount_for(coupon: Coupon, subtotal: Decimal, currency: str) -> Decimal:
    """The discount on ``subtotal`` (rounded down, never more than the subtotal)."""
    if coupon.kind == Coupon.KIND_PERCENT:
        raw = subtotal * Decimal(coupon.value) / Decimal(100)
    else:
        raw = Decimal(coupon.value)
    discount = min(max(raw, Decimal(0)), subtotal)
    return discount.quantize(quantum(currency), rounding=ROUND_DOWN).quantize(Decimal("0.01"))


def check_coupon(
    code: Any, *, subtotal: Decimal, currency: str, now: datetime | None = None
) -> AppliedCoupon:
    """The coupon for ``code`` and its discount, or :class:`CouponError`."""
    normalized = normalize_code(code)
    coupon = Coupon.objects.filter(code=normalized).first() if normalized else None
    if coupon is None:
        raise CouponError(REASON_NOT_FOUND)
    moment = now or timezone.now()
    if not coupon.is_active:
        raise CouponError(REASON_INACTIVE)
    if coupon.starts_at and moment < coupon.starts_at:
        raise CouponError(REASON_NOT_STARTED)
    if coupon.expires_at and moment >= coupon.expires_at:
        raise CouponError(REASON_EXPIRED)
    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        raise CouponError(REASON_USED_UP)
    if str(coupon.currency).upper() != str(currency).upper():
        raise CouponError(REASON_CURRENCY)
    if subtotal < Decimal(coupon.min_order_amount):
        raise CouponError(REASON_BELOW_MINIMUM, minimum=coupon.min_order_amount, currency=coupon.currency)
    return AppliedCoupon(coupon=coupon, discount=discount_for(coupon, subtotal, currency))


def redeem_coupon(applied: AppliedCoupon) -> None:
    """Count one use; raises ``used_up`` when another order took the last one.

    One conditional UPDATE, so concurrent checkouts cannot exceed ``max_uses``.
    Call it inside the checkout transaction.
    """
    updated = (
        Coupon.objects.filter(pk=applied.coupon.pk, is_active=True)
        .filter(Q(max_uses__isnull=True) | Q(used_count__lt=F("max_uses")))
        .update(used_count=F("used_count") + 1)
    )
    if not updated:
        raise CouponError(REASON_USED_UP)


def release_coupon(order: Order) -> bool:
    """Give a cancelled order's coupon use back (once). True when one was released."""
    if not order.coupon_code or (order.metadata or {}).get("coupon_released"):
        return False
    Coupon.objects.filter(code=order.coupon_code, used_count__gt=0).update(
        used_count=F("used_count") - 1
    )
    order.metadata = {**(order.metadata or {}), "coupon_released": True}
    order.save(update_fields=["metadata", "updated_at"])
    return True
