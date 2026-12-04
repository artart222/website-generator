"""Sign-in rate limit for the studio: failed sign-ins per IP address and per account.

After ``WG_STUDIO_LOGIN_MAX_FAILURES`` failures for one account, or
``WG_STUDIO_LOGIN_IP_MAX_FAILURES`` from one IP address, within
``WG_STUDIO_LOGIN_WINDOW`` seconds, sign-in is refused for
``WG_STUDIO_LOGIN_LOCKOUT`` seconds, even with the right password. A
successful sign-in clears the account's and the address's count. ``0``
turns a limit off. Counts live in the database, so every worker process
shares them. Failures and lockouts are logged and, with the shop runtime
installed, written to its audit log. ``manage.py studio_unlock`` lifts a
lockout.
"""

from __future__ import annotations

import ipaddress
import logging
import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from . import nav
from .models import LoginThrottle

logger = logging.getLogger("wg_studio.security")

KEY_LENGTH = 191


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Limits:
    account_failures: int
    ip_failures: int
    window: timedelta
    lockout: timedelta

    @classmethod
    def from_env(cls) -> Limits:
        return cls(
            account_failures=_env_int("WG_STUDIO_LOGIN_MAX_FAILURES", 5),
            ip_failures=_env_int("WG_STUDIO_LOGIN_IP_MAX_FAILURES", 20),
            window=timedelta(seconds=_env_int("WG_STUDIO_LOGIN_WINDOW", 900)),
            lockout=timedelta(seconds=_env_int("WG_STUDIO_LOGIN_LOCKOUT", 900)),
        )

    def maximum(self, scope: str) -> int:
        return self.ip_failures if scope == LoginThrottle.SCOPE_IP else self.account_failures


def client_ip(request: HttpRequest) -> str:
    """The client address; with ``WG_NUM_PROXIES=N`` the N-th address from the
    right of ``X-Forwarded-For`` (the one the nearest trusted proxy saw)."""
    remote = str(request.META.get("REMOTE_ADDR", "") or "")
    proxies = _env_int("WG_NUM_PROXIES", 0)
    forwarded = str(request.META.get("HTTP_X_FORWARDED_FOR", "") or "")
    if proxies and forwarded:
        addresses = [part.strip() for part in forwarded.split(",") if part.strip()]
        if addresses:
            remote = addresses[-min(proxies, len(addresses))]
    try:
        return str(ipaddress.ip_address(remote))
    except ValueError:
        return "unknown"


def account_key(username: str) -> str:
    return username.strip().casefold()[:KEY_LENGTH]


def _keys(ip: str, username: str) -> list[tuple[str, str]]:
    keys = [(LoginThrottle.SCOPE_IP, ip[:KEY_LENGTH])]
    if account_key(username):
        keys.append((LoginThrottle.SCOPE_ACCOUNT, account_key(username)))
    return keys


def locked_until(ip: str, username: str, *, now: datetime | None = None) -> datetime | None:
    """When the lockout of this address or account ends (``None``: not locked)."""
    now = now or timezone.now()
    limits = Limits.from_env()
    latest = None
    for scope, key in _keys(ip, username):
        if not limits.maximum(scope):
            continue
        row = LoginThrottle.objects.filter(scope=scope, key=key, locked_until__gt=now).first()
        if row is not None and (latest is None or row.locked_until > latest):
            latest = row.locked_until
    return latest


def minutes_left(until: datetime, *, now: datetime | None = None) -> int:
    seconds = (until - (now or timezone.now())).total_seconds()
    return max(1, math.ceil(seconds / 60))


def record_failure(ip: str, username: str) -> datetime | None:
    """Count one failed sign-in; returns the lockout end when this one locks."""
    now = timezone.now()
    limits = Limits.from_env()
    locked = None
    with transaction.atomic():
        # Rows nobody failed on for a whole window are forgotten.
        LoginThrottle.objects.filter(last_failure_at__lt=now - limits.window).filter(
            locked_until__isnull=True
        ).delete()
        for scope, key in _keys(ip, username):
            maximum = limits.maximum(scope)
            if not maximum:
                continue
            row, _ = LoginThrottle.objects.select_for_update().get_or_create(scope=scope, key=key)
            if row.first_failure_at is None or row.first_failure_at < now - limits.window:
                row.failures = 0
                row.first_failure_at = now
            row.failures += 1
            row.last_failure_at = now
            if row.failures >= maximum and limits.lockout:
                row.locked_until = now + limits.lockout
                row.failures = 0
                row.first_failure_at = None
                locked = max(locked, row.locked_until) if locked else row.locked_until
                audit(
                    "studio.login_locked",
                    username,
                    ip,
                    f"Studio sign-in locked for this {scope} after {maximum} failed attempts.",
                    {"scope": scope, "locked_until": row.locked_until.isoformat()},
                )
            row.save()
    audit("studio.login_failed", username, ip, "Failed studio sign-in.", {})
    return locked


def record_success(ip: str, username: str) -> None:
    for scope, key in _keys(ip, username):
        LoginThrottle.objects.filter(scope=scope, key=key).delete()


def unlock(*, username: str = "", ip: str = "", everything: bool = False) -> int:
    rows = LoginThrottle.objects.all()
    if not everything:
        keys = []
        if username:
            keys.append((LoginThrottle.SCOPE_ACCOUNT, account_key(username)))
        if ip:
            keys.append((LoginThrottle.SCOPE_IP, ip))
        if not keys:
            return 0
        rows = LoginThrottle.objects.none()
        for scope, key in keys:
            rows = rows | LoginThrottle.objects.filter(scope=scope, key=key)
    count, _ = rows.delete()
    return int(count)


def audit(action: str, username: str, ip: str, description: str, metadata: dict[str, object]) -> None:
    """Log a sign-in event; with the shop runtime also into its audit log."""
    level = logging.WARNING if action != "studio.login_failed" else logging.INFO
    logger.log(level, "%s user=%r ip=%s %s", action, username[:150], ip, metadata or "")
    if nav.shop_enabled():
        from wg_runtime.runtime.audit import log_audit_event

        log_audit_event(
            action=action,
            actor=username[:150],
            description=description,
            metadata={"source": "studio", "ip": ip, **metadata},
        )
