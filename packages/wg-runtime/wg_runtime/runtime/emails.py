"""Order e-mails: placed, paid and shipped, to the customer and the seller (item 4.11).

Off unless ``WG_EMAIL_NOTIFICATIONS=True``. Each e-mail is an outbox event
(domain ``email``) with an idempotency key per order and kind, so it is sent
once, retried with back-off when the SMTP server fails, and never blocks
checkout. The text is rendered when it is sent, from the order in the
database, in the site's language (fa/en templates), with amounts in rial
(Toman only when the site opts in) and Jalali dates on Persian sites.
"""

from __future__ import annotations

import logging
import os
import re
import smtplib
from datetime import tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import EmailMessage, mailers
from django.core.validators import validate_email
from django.template.loader import render_to_string
from django.utils import timezone
from wg_contracts.integrations import AdapterResult, error_result, ok_result
from wg_contracts.l10n import (
    LocaleSettings,
    format_date,
    format_money,
    format_number,
    locale_settings_from_config,
    localize_digits,
    primary_language,
)

from .integrations.outbox import enqueue_integration_event
from .integrations.registry import integrations_config_path, load_yaml_config
from .models import Order
from .redirects import with_query

logger = logging.getLogger(__name__)

EMAIL_DOMAIN = "email"
ORDER_PLACED = "order_placed"
ORDER_PAID = "order_paid"
ORDER_SHIPPED = "order_shipped"
KINDS = (ORDER_PLACED, ORDER_PAID, ORDER_SHIPPED)
LANGUAGES = ("fa", "en")


def emails_enabled() -> bool:
    return bool(getattr(settings, "WG_EMAIL_NOTIFICATIONS", False))


def queue_order_email(order: Order, kind: str) -> None:
    """Queue the ``kind`` e-mails of ``order`` (no-op when e-mails are off)."""
    if not emails_enabled() or kind not in KINDS:
        return
    enqueue_integration_event(
        event_type=f"email.{kind}",
        provider_domain=EMAIL_DOMAIN,
        provider_name="smtp",
        payload={"order_id": order.order_id, "kind": kind},
        idempotency_key=f"email:{kind}:{order.order_id}",
        sync_fallback=True,
    )


class _Dotted:
    """``config.get("site.language")`` over a plain YAML mapping."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def get(self, key: str, default: Any = None) -> Any:
        cursor: Any = self.data
        for part in key.split("."):
            if not isinstance(cursor, dict) or part not in cursor:
                return default
            cursor = cursor[part]
        return cursor


def site_settings() -> tuple[str, LocaleSettings]:
    """``(shop name, locale)`` from config.yaml; ``WG_EMAIL_LANGUAGE`` overrides the language."""
    path = integrations_config_path()
    data = load_yaml_config(path) if path else {}
    config = _Dotted(data)
    override = str(getattr(settings, "WG_EMAIL_LANGUAGE", "") or "")
    if override:
        site = dict(data.get("site") or {}) if isinstance(data.get("site"), dict) else {}
        site["language"] = override
        config = _Dotted({**data, "site": site})
    name = str(getattr(settings, "WG_EMAIL_SHOP_NAME", "") or config.get("site.name", "") or "")
    return name, locale_settings_from_config(config)


def customer_email(order: Order) -> str:
    value = str((order.metadata or {}).get("customer_email") or "").strip()
    try:
        validate_email(value)
    except ValidationError:
        return ""
    return value


def seller_emails() -> list[str]:
    return [address for address in getattr(settings, "WG_EMAIL_SELLER", []) or [] if address]


def email_zone() -> tzinfo:
    """``WG_EMAIL_TIME_ZONE``, else ``WG_STUDIO_TIME_ZONE``, else Asia/Tehran."""
    name = (os.environ.get("WG_EMAIL_TIME_ZONE") or os.environ.get("WG_STUDIO_TIME_ZONE") or "Asia/Tehran").strip()
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _context(order: Order, kind: str, locale: LocaleSettings, shop_name: str) -> dict[str, Any]:
    created = order.created_at.astimezone(email_zone()) if timezone.is_aware(order.created_at) else order.created_at
    metadata = order.metadata or {}
    separator = "، " if primary_language(locale.language) == "fa" else ", "
    return {
        "order": order,
        "kind": kind,
        "shop_name": shop_name,
        "date": f"{format_date(created.date(), locale)}{separator}{localize_digits(created.strftime('%H:%M'), locale.digits)}",
        "lines": [
            {
                "title": line.title,
                "quantity": format_number(line.quantity, locale),
                "total": format_money(line.price * line.quantity, line.currency, locale),
            }
            for line in order.lines.order_by("pk")
        ],
        "subtotal": format_money(order.subtotal_amount, order.currency, locale),
        "discount": format_money(order.discount_amount, order.currency, locale) if order.discount_amount else "",
        "coupon": order.coupon_code,
        "shipping": format_money(order.shipping_amount, order.currency, locale),
        "tax": format_money(order.tax_amount, order.currency, locale),
        "total": format_money(order.total_amount, order.currency, locale),
        "manual": metadata.get("payment_method") == "manual",
        "instructions": metadata.get("payment_instructions") or {},
        "status_link": with_query(order.status_url, {"order_id": order.order_id}) if order.status_url else "",
        "customer": customer_email(order),
        "customer_name": str(metadata.get("customer_name") or ""),
    }


def render_email(order: Order, kind: str, audience: str) -> tuple[str, str]:
    """``(subject, body)`` of one e-mail, in the site's language."""
    shop_name, locale = site_settings()
    language = primary_language(locale.language)
    language = language if language in LANGUAGES else "en"
    text = render_to_string(
        f"wg_runtime/email/{language}/{kind}_{audience}.txt", _context(order, kind, locale, shop_name)
    ).strip()
    subject, _, body = text.partition("\n")
    return subject.strip(), re.sub(r"\n{3,}", "\n\n", body.strip()) + "\n"


def send_order_email(payload: dict[str, Any]) -> AdapterResult:
    """Outbox handler for the ``email`` domain."""
    order = Order.objects.filter(order_id=str(payload.get("order_id", ""))).first()
    kind = str(payload.get("kind", ""))
    if order is None or kind not in KINDS:
        return error_result(provider="smtp", code="unknown_order", message="Order or e-mail kind not found.", retryable=False)
    messages = []
    customer = customer_email(order)
    if customer:
        subject, body = render_email(order, kind, "customer")
        messages.append(EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [customer]))
    sellers = seller_emails()
    if sellers:
        subject, body = render_email(order, kind, "seller")
        messages.append(EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, sellers))
    if not messages:
        return ok_result(provider="smtp", result_id=order.order_id, metadata={"sent": 0, "reason": "no recipients"})
    try:
        sent = mailers.default.send_messages(messages)
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("Order e-mail %s for %s failed: %s", kind, order.order_id, exc)
        return error_result(provider="smtp", code="smtp_error", message=str(exc), retryable=True)
    return ok_result(provider="smtp", result_id=order.order_id, metadata={"sent": int(sent or 0)})
