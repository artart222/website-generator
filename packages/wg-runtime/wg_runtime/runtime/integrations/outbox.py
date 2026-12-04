from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from wg_contracts.integrations import AdapterResult, is_error_result

from wg_runtime.runtime.models import IntegrationOutboxEvent

from .context import IntegrationResolutionError, get_runtime_integration_context
from .registry import site_private_paths

logger = logging.getLogger(__name__)

RETRYABLE_DOMAINS = {"notifications", "shipping", "accounting", "email"}


def _compute_backoff(attempts: int) -> timedelta:
    seconds = min(3600, max(10, 2 ** max(1, attempts)))
    return timedelta(seconds=seconds)


def enqueue_integration_event(
    *,
    event_type: str,
    provider_domain: str,
    provider_name: str,
    payload: dict[str, Any],
    idempotency_key: str = "",
    metadata: dict[str, Any] | None = None,
    max_attempts: int = 5,
    sync_fallback: bool = False,
) -> IntegrationOutboxEvent:
    event_idempotency_key = idempotency_key.strip()
    if event_idempotency_key:
        existing = IntegrationOutboxEvent.objects.filter(
            idempotency_key=event_idempotency_key
        ).first()
        if existing is not None:
            return existing  # type: ignore[no-any-return]  # untyped Django ORM

    event = IntegrationOutboxEvent.objects.create(
        event_type=str(event_type),
        provider_domain=str(provider_domain),
        provider_name=str(provider_name),
        payload=payload or {},
        metadata=metadata or {},
        max_attempts=max(1, int(max_attempts)),
        idempotency_key=event_idempotency_key,
        next_attempt_at=timezone.now(),
    )

    # Dispatch only after the surrounding transaction commits, so a worker
    # never picks up an event whose row (or order state) was rolled back.
    transaction.on_commit(lambda: _dispatch_best_effort(event.id, sync_fallback=sync_fallback), robust=True)
    return event  # type: ignore[no-any-return]  # untyped Django ORM


def _dispatch_best_effort(event_id: int, *, sync_fallback: bool = False) -> None:
    """Hand the event to Celery. With ``sync_fallback`` (order e-mails) it is
    processed right here when ``WG_EMAIL_SYNC`` is on or the broker cannot be
    reached, so e-mails also go out on a setup without a worker."""
    from django.conf import settings

    if sync_fallback and getattr(settings, "WG_EMAIL_SYNC", False):
        _process_quietly(event_id)
        return
    # Import lazily to avoid Celery import cycles during Django startup.
    try:
        from .tasks import dispatch_outbox_event

        dispatch_outbox_event.delay(event_id)
    except Exception:  # pylint: disable=broad-exception-caught
        if sync_fallback:
            logger.info("Celery is not reachable; processing outbox event %s now.", event_id)
            _process_quietly(event_id)
            return
        # Best effort enqueue: processing is retried by scanner task.
        logger.debug("Could not enqueue outbox event %s", event_id, exc_info=True)


def _process_quietly(event_id: int) -> None:
    try:
        process_outbox_event(event_id)
    except Exception:  # pylint: disable=broad-exception-caught
        # The event stays failed/pending and is retried later; never break the request.
        logger.exception("Processing outbox event %s failed", event_id)


def _dispatch_with_adapter(
    *,
    domain: str,
    event_type: str,
    payload: dict[str, Any],
    provider_name: str,
) -> AdapterResult:
    if domain == "email":
        from wg_runtime.runtime.emails import send_order_email

        return send_order_email(payload)
    context = get_runtime_integration_context()
    adapter, binding = context.resolve_adapter(domain=domain, provider_name=provider_name)
    if adapter is None or binding is None:
        return {
            "status": "error",
            "provider": "",
            "metadata": {},
            "error": {
                "code": "provider_not_configured",
                "message": f"No provider configured for domain '{domain}'.",
                "retryable": False,
                "details": {"domain": domain},
            },
        }

    provider_cfg = dict(binding.provider_config)
    if domain == "notifications":
        return adapter.send_notification(payload, provider_cfg)
    if domain == "shipping":
        if event_type == "order_paid":
            return adapter.create_shipment(payload, provider_cfg)
        return adapter.quote_shipping(payload, provider_cfg)
    if domain == "accounting":
        # Server-side files stay out of the published site (item 4.10).
        for key, value in site_private_paths().items():
            provider_cfg.setdefault(key, value)
        return adapter.export_record(payload, provider_cfg)
    raise IntegrationResolutionError(f"Unsupported outbox domain '{domain}'.")


def process_outbox_event(event_id: int) -> IntegrationOutboxEvent:
    """Run one event inside the site it belongs to (several sites: its
    ``site_key``), so its config, files and queries are that site's."""
    from wg_contracts.sites import activate, multi_site_enabled

    site_key = (
        IntegrationOutboxEvent.all_sites.filter(id=event_id).values_list("site_key", flat=True).first()
    )
    event: IntegrationOutboxEvent
    if site_key and multi_site_enabled():
        with activate(site_key):
            event = _process_outbox_event(event_id)
    else:
        event = _process_outbox_event(event_id)
    return event


@transaction.atomic
def _process_outbox_event(event_id: int) -> IntegrationOutboxEvent:
    """Run one event. Atomic, because ``select_for_update`` needs a transaction
    on PostgreSQL (Celery tasks and the sync fallback run outside one)."""
    event = (
        IntegrationOutboxEvent.objects.select_for_update()
        .filter(id=event_id)
        .first()
    )
    if event is None:
        raise ValueError(f"Outbox event '{event_id}' was not found.")

    if event.status == IntegrationOutboxEvent.STATUS_SUCCEEDED:
        return event  # type: ignore[no-any-return]  # untyped Django ORM

    event.status = IntegrationOutboxEvent.STATUS_PROCESSING
    event.save(update_fields=["status", "updated_at"])

    try:
        result = _dispatch_with_adapter(
            domain=event.provider_domain,
            event_type=event.event_type,
            payload=dict(event.payload or {}),
            provider_name=event.provider_name,
        )
    except Exception as exc:  # noqa: BLE001 - adapter failures are recorded
        result = {
            "status": "error",
            "provider": event.provider_name,
            "metadata": {},
            "error": {
                "code": "dispatch_exception",
                "message": str(exc),
                "retryable": True,
                "details": {"exception_type": exc.__class__.__name__},
            },
        }

    event.result_payload = dict(result.get("metadata", {}) or {})
    error_cfg = result.get("error", {}) if isinstance(result, dict) else {}
    retryable = bool(error_cfg.get("retryable", False))
    if not isinstance(result, dict) or is_error_result(result):
        event.attempts += 1
        event.last_error = str(error_cfg.get("message", "Unknown integration error"))
        if event.attempts >= event.max_attempts:
            event.status = IntegrationOutboxEvent.STATUS_DEAD_LETTER
            event.next_attempt_at = None
        else:
            event.status = IntegrationOutboxEvent.STATUS_FAILED
            if event.provider_domain in RETRYABLE_DOMAINS and retryable:
                event.next_attempt_at = timezone.now() + _compute_backoff(event.attempts)
            else:
                event.next_attempt_at = None
        event.save(
            update_fields=[
                "status",
                "attempts",
                "last_error",
                "result_payload",
                "next_attempt_at",
                "updated_at",
            ]
        )
        return event  # type: ignore[no-any-return]  # untyped Django ORM

    event.status = IntegrationOutboxEvent.STATUS_SUCCEEDED
    event.last_error = ""
    event.next_attempt_at = None
    event.save(
        update_fields=[
            "status",
            "last_error",
            "result_payload",
            "next_attempt_at",
            "updated_at",
        ]
    )
    return event  # type: ignore[no-any-return]  # untyped Django ORM


def requeue_dead_letter_event(event_id: int) -> IntegrationOutboxEvent:
    event = IntegrationOutboxEvent.objects.filter(id=event_id).first()
    if event is None:
        raise ValueError(f"Outbox event '{event_id}' was not found.")
    event.status = IntegrationOutboxEvent.STATUS_PENDING
    event.last_error = ""
    event.next_attempt_at = timezone.now()
    event.save(update_fields=["status", "last_error", "next_attempt_at", "updated_at"])
    return event  # type: ignore[no-any-return]  # untyped Django ORM


def list_due_outbox_event_ids(*, limit: int = 100) -> list[int]:
    now = timezone.now()
    due_qs = IntegrationOutboxEvent.objects.filter(
        status__in=[
            IntegrationOutboxEvent.STATUS_PENDING,
            IntegrationOutboxEvent.STATUS_FAILED,
        ],
    ).filter(
        Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)
    )
    return list(due_qs.order_by("created_at").values_list("id", flat=True)[: max(1, int(limit))])
