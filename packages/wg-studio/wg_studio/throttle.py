"""Sign-in rate limit for the studio: failed sign-ins per IP address and per account.

After ``WG_STUDIO_LOGIN_MAX_FAILURES`` failures for one account, or
``WG_STUDIO_LOGIN_IP_MAX_FAILURES`` from one IP address, within
``WG_STUDIO_LOGIN_WINDOW`` seconds, sign-in is refused for
``WG_STUDIO_LOGIN_LOCKOUT`` seconds, even with the right password. A
successful sign-in clears the account's and the address's count. ``0``
turns a limit off. Counts live in the database, so every worker process
shares them. Failures and lockouts are logged and, with the shop runtime
installed, written to its audit log. ``manage.py studio_unlock`` lifts a
lockout. The engine is :mod:`wg_contracts.login_limits`, shared with the
runtime's ``/admin/`` sign-in.
"""

from __future__ import annotations

import logging
from datetime import datetime

from django.http import HttpRequest
from django.utils import timezone
from wg_contracts import login_limits

from . import nav
from .models import LoginThrottle

logger = logging.getLogger("wg_studio.security")

PREFIXES = ("WG_STUDIO_LOGIN_",)


def audit(action: str, username: str, ip: str, description: str, metadata: dict[str, object]) -> None:
    """Log a sign-in event; with the shop runtime also into its audit log."""
    level = logging.WARNING if action != "studio.login_failed" else logging.INFO
    logger.log(level, "%s user=%r ip=%s %s", action, username[:150], ip, metadata or "")
    from .audit import record

    record(username, action, description, {"ip": ip, **metadata}, runtime=False, ip=ip)
    if nav.shop_enabled():
        from wg_runtime.runtime.audit import log_audit_event

        log_audit_event(
            action=action,
            actor=username[:150],
            description=f"Studio: {description}",
            metadata={"source": "studio", "ip": ip, **metadata},
        )


limiter = login_limits.LoginLimiter(LoginThrottle, label="studio", prefixes=PREFIXES, audit=audit)


def client_ip(request: HttpRequest) -> str:
    return str(login_limits.client_ip(request.META))


def minutes_left(until: datetime, *, now: datetime | None = None) -> int:
    return int(login_limits.minutes_left(until, now or timezone.now()))


locked_until = limiter.locked_until
record_failure = limiter.record_failure
record_success = limiter.record_success
blocked = limiter.blocked
unlock = limiter.unlock
