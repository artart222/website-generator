"""The studio's activity log: who did what, also without the shop runtime.

Every entry goes into :class:`~wg_studio.models.StudioAuditEvent` (the
**Activity** page) and, when the order runtime is installed, into its audit
log as well, as before.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest

from . import nav


def _actor(who: HttpRequest | str) -> str:
    if isinstance(who, str):
        return who[:150]
    user = getattr(who, "user", None)
    return str(user.get_username())[:150] if user is not None and user.is_authenticated else ""


def _ip(who: HttpRequest | str) -> str:
    if isinstance(who, str):
        return ""
    from . import throttle

    return throttle.client_ip(who)


def record(
    who: HttpRequest | str,
    action: str,
    description: str,
    metadata: dict[str, Any] | None = None,
    *,
    runtime: bool = True,
    ip: str | None = None,
) -> None:
    """Log one studio action. ``who`` is the request (its user) or a user name."""
    from .models import StudioAuditEvent

    data = {"source": "studio", **(metadata or {})}
    StudioAuditEvent.objects.create(
        actor=_actor(who), action=action[:120], description=description, metadata=data,
        ip=(ip if ip is not None else _ip(who))[:64],
    )
    if runtime and nav.shop_enabled():
        from wg_runtime.runtime.audit import log_audit_event

        log_audit_event(action=action, actor=_actor(who), description=description, metadata=data)
