"""Coupons in the studio (Phase 5). Loaded only when wg-runtime is installed.

The storefront never sends an amount: the runtime checks the code and works
out the discount itself (:mod:`wg_runtime.runtime.coupons`). Here the owner
creates, edits and turns coupons on or off; a coupon that orders used is
never deleted, so old orders keep pointing at it.
"""

from __future__ import annotations

from decimal import Decimal

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from wg_contracts.l10n import format_number
from wg_runtime.runtime.audit import log_model_audit_event
from wg_runtime.runtime.models import Coupon, Order

from .audit import record
from .auth import owner_required
from .money import default_currency, money, panel_locale, when
from .shop_forms import CouponForm
from .sitefiles import load_site_config
from .views import studio_context


def _audit(request: HttpRequest, coupon: Coupon, action: str, description: str) -> None:
    log_model_audit_event(
        action=action,
        user=request.user,
        instance=coupon,
        description=description,
        metadata={"source": "studio", "code": coupon.code},
    )
    record(request, action, description, {"code": coupon.code}, runtime=False)


def discount_label(coupon: Coupon, site: object = None) -> str:
    """``10%`` or a money amount, in the panel's digits."""
    if coupon.kind == Coupon.KIND_PERCENT:
        settings = panel_locale(site)  # type: ignore[arg-type]
        number = format_number(Decimal(coupon.value).normalize(), settings)
        return f"{number}٪" if settings.language == "fa" else f"{number}%"
    return money(coupon.value, coupon.currency, site)  # type: ignore[arg-type]


def coupon_state(coupon: Coupon) -> str:
    """active | inactive | scheduled | expired | used_up (for the status badge)."""
    now = timezone.now()
    if not coupon.is_active:
        return "inactive"
    if coupon.expires_at and now >= coupon.expires_at:
        return "expired"
    if coupon.max_uses is not None and coupon.used_count >= coupon.max_uses:
        return "used_up"
    if coupon.starts_at and now < coupon.starts_at:
        return "scheduled"
    return "active"


@owner_required
def coupon_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    rows = [
        {
            "coupon": coupon,
            "discount": discount_label(coupon, site),
            "minimum": money(coupon.min_order_amount, coupon.currency, site) if coupon.min_order_amount else "",
            "expires": when(coupon.expires_at) if coupon.expires_at else "",
            "state": coupon_state(coupon),
        }
        for coupon in Coupon.objects.order_by("-created_at", "code")
    ]
    return render(request, "wg_studio/coupons.html", studio_context(request, site=site, rows=rows))


@owner_required
def coupon_edit(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    site = load_site_config()
    coupon = get_object_or_404(Coupon, pk=pk) if pk else None
    initial = {} if coupon else {"currency": default_currency(site), "kind": Coupon.KIND_PERCENT}
    form = CouponForm(request.POST or None, instance=coupon, initial=initial)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        _audit(
            request, saved,
            "studio.create" if coupon is None else "studio.update",
            f"Coupon {saved.code} {'created' if coupon is None else 'updated'} in the studio.",
        )
        messages.success(request, _("Coupon saved. It works at checkout right away; no build is needed."))
        return redirect("wg_studio:coupon_edit", pk=saved.pk)
    orders = []
    if coupon is not None:
        orders = list(Order.objects.filter(coupon_code=coupon.code).order_by("-created_at")[:20])
    return render(
        request,
        "wg_studio/coupon_edit.html",
        studio_context(
            request, site=site, form=form, coupon=coupon,
            state=coupon_state(coupon) if coupon else "",
            order_rows=[
                {"order": order, "discount": money(order.discount_amount, order.currency, site),
                 "total": money(order.total_amount, order.currency, site), "created": when(order.created_at)}
                for order in orders
            ],
        ),
    )


@owner_required
@require_POST
def coupon_toggle(request: HttpRequest, pk: int) -> HttpResponse:
    coupon = get_object_or_404(Coupon, pk=pk)
    coupon.is_active = not coupon.is_active
    coupon.save(update_fields=["is_active", "updated_at"])
    _audit(
        request, coupon, "studio.update",
        f"Coupon {coupon.code} turned {'on' if coupon.is_active else 'off'} in the studio.",
    )
    messages.success(request, _("Coupon turned on.") if coupon.is_active else _("Coupon turned off."))
    return redirect("wg_studio:coupon_edit", pk=pk)
