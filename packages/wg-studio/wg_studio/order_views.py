"""Orders (Phase 3.4). Loaded only when wg-runtime is installed.

The studio never writes ``Order.status``: every change goes through the
runtime's services and state machine (confirm a manual payment, cancel an
unpaid order, mark a paid order fulfilled), always as a POST with CSRF.
Unpaid orders are never cancelled automatically.
"""

from __future__ import annotations

from typing import Any

from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST
from wg_runtime.runtime.audit import get_actor_label
from wg_runtime.runtime.integrations.context import IntegrationResolutionError
from wg_runtime.runtime.integrations.services import (
    cancel_unpaid_order,
    confirm_manual_payment,
    mark_order_fulfilled,
)
from wg_runtime.runtime.integrations.state_machine import (
    InvalidTransitionError,
    can_transition,
)
from wg_runtime.runtime.models import AuditEvent, Order

from .auth import orders_required
from .money import money, when
from .sitefiles import load_site_config
from .views import studio_context

STATUS_LABELS = {
    Order.STATUS_DRAFT: gettext_lazy("Draft"),
    Order.STATUS_PENDING_PAYMENT: gettext_lazy("Waiting for payment"),
    Order.STATUS_PAID: gettext_lazy("Paid"),
    Order.STATUS_FULFILLED: gettext_lazy("Sent"),
    Order.STATUS_PARTIALLY_REFUNDED: gettext_lazy("Partly refunded"),
    Order.STATUS_REFUNDED: gettext_lazy("Refunded"),
    Order.STATUS_CANCELLED: gettext_lazy("Cancelled"),
    Order.STATUS_FAILED: gettext_lazy("Payment failed"),
}
STATUS_BADGES = {
    Order.STATUS_PENDING_PAYMENT: "run",
    Order.STATUS_PAID: "ok",
    Order.STATUS_FULFILLED: "ok",
    Order.STATUS_FAILED: "fail",
    Order.STATUS_CANCELLED: "fail",
}
UNPAID = {Order.STATUS_DRAFT, Order.STATUS_PENDING_PAYMENT, Order.STATUS_FAILED}
INSTRUCTION_LABELS = {
    "card_number": gettext_lazy("Card number"),
    "account_holder": gettext_lazy("Account holder"),
    "bank_name": gettext_lazy("Bank"),
    "instructions": gettext_lazy("Note for the customer"),
}
INTERNAL_METADATA = {"integration_provider", "integration_adapter", "payment_method", "payment_instructions"}


class PaymentForm(forms.Form):
    reference = forms.CharField(
        label=gettext_lazy("Transfer reference (optional)"), required=False, max_length=128,
        widget=forms.TextInput(attrs={"dir": "ltr"}),
    )
    note = forms.CharField(label=gettext_lazy("Note (optional)"), required=False, max_length=500)


def _status(order: Order) -> dict[str, Any]:
    return {"label": STATUS_LABELS.get(order.status, order.status), "badge": STATUS_BADGES.get(order.status, "")}


def is_manual(order: Order) -> bool:
    return str((order.metadata or {}).get("payment_method", "")) == "manual"


def available_actions(order: Order) -> list[str]:
    actions = []
    if is_manual(order) and can_transition(order.status, Order.STATUS_PAID) and order.status != Order.STATUS_PAID:
        actions.append("confirm_payment")
    if order.status == Order.STATUS_PAID:
        actions.append("fulfill")
    if order.status in UNPAID:
        actions.append("cancel")
    return actions


@orders_required
def order_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    status = request.GET.get("status", "")
    orders = Order.objects.order_by("-created_at")
    if status in STATUS_LABELS:
        orders = orders.filter(status=status)
    page = Paginator(orders, 50).get_page(request.GET.get("page"))
    rows = [
        {"order": order, "total": money(order.total_amount, order.currency, site), "status": _status(order),
         "created": when(order.created_at)}
        for order in page
    ]
    filters = [("", _("All"))] + [(key, label) for key, label in STATUS_LABELS.items()]
    return render(
        request,
        "wg_studio/orders.html",
        studio_context(request, site=site, rows=rows, page=page, status=status, filters=filters),
    )


@orders_required
def order_detail(request: HttpRequest, order_id: str) -> HttpResponse:
    site = load_site_config()
    order = get_object_or_404(Order, order_id=order_id)
    lines = [
        {"line": line, "price": money(line.price, line.currency, site),
         "total": money(line.price * line.quantity, line.currency, site)}
        for line in order.lines.all()
    ]
    history = AuditEvent.objects.filter(
        model_name="Order", object_id=str(order.pk), action="order.status_transition"
    ).order_by("timestamp", "pk")
    timeline = [
        {"event": event, "when": when(event.timestamp),
         "from": STATUS_LABELS.get(event.metadata.get("from_status"), event.metadata.get("from_status")),
         "to": STATUS_LABELS.get(event.metadata.get("to_status"), event.metadata.get("to_status"))}
        for event in history
    ]
    metadata = order.metadata or {}
    details = {key: value for key, value in metadata.items() if key not in INTERNAL_METADATA}
    return render(
        request,
        "wg_studio/order_detail.html",
        studio_context(
            request, site=site, order=order, status=_status(order), lines=lines, timeline=timeline,
            totals={
                "subtotal": money(order.subtotal_amount, order.currency, site),
                "discount": money(order.discount_amount, order.currency, site) if order.discount_amount else "",
                "coupon": order.coupon_code,
                "shipping": money(order.shipping_amount, order.currency, site),
                "tax": money(order.tax_amount, order.currency, site),
                "total": money(order.total_amount, order.currency, site),
            },
            created=when(order.created_at), manual=is_manual(order), instructions=[
                {"label": INSTRUCTION_LABELS.get(key, key), "value": value, "ltr": key == "card_number"}
                for key, value in (metadata.get("payment_instructions") or {}).items()
            ],
            details=details, actions=available_actions(order), payment_form=PaymentForm(),
            attempts=order.payment_attempts.order_by("created_at"),
        ),
    )


@orders_required
@require_POST
def order_action(request: HttpRequest, order_id: str) -> HttpResponse:
    order = get_object_or_404(Order, order_id=order_id)
    action = request.POST.get("action", "")
    actor = get_actor_label(request.user)
    try:
        if action == "confirm_payment":
            form = PaymentForm(request.POST)
            form.is_valid()
            confirm_manual_payment(
                order=order, actor=actor,
                reference=form.cleaned_data.get("reference", ""), note=form.cleaned_data.get("note", ""),
            )
            messages.success(request, _("Payment recorded. The order is paid."))
        elif action == "fulfill":
            mark_order_fulfilled(order=order, actor=actor)
            messages.success(request, _("The order is marked as sent."))
        elif action == "cancel":
            cancel_unpaid_order(order=order, actor=actor, reason="cancelled_in_studio")
            messages.success(request, _("The order is cancelled."))
        else:
            messages.error(request, _("Unknown action."))
    except InvalidTransitionError:
        messages.error(request, _("This order cannot do that in its current status."))
    except IntegrationResolutionError:
        messages.error(request, _("This order was not paid by card-to-card, so it cannot be confirmed here."))
    return redirect("wg_studio:order_detail", order_id=order.order_id)
