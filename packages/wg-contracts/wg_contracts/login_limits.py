"""Sign-in attempt limits shared by the studio and the runtime's ``/admin/``.

Failed sign-ins are counted per IP address and per account in a Django model
with the fields ``scope``, ``key``, ``failures``, ``first_failure_at``,
``last_failure_at`` and ``locked_until`` (each app owns its own table). After
too many failures within the window, sign-in is refused for the lockout time,
even with the right password; a successful sign-in clears the counts; ``0``
turns a limit off. The counts live in the database, so every worker process
shares them.

Limits come from the environment. Each app names its settings prefixes, the
first one set wins, e.g. the admin reads ``WG_ADMIN_LOGIN_MAX_FAILURES`` and
falls back to ``WG_STUDIO_LOGIN_MAX_FAILURES``:

``*_MAX_FAILURES`` (5)      failures per account
``*_IP_MAX_FAILURES`` (20)  failures per IP address
``*_WINDOW`` (900)          seconds the failures are counted over
``*_LOCKOUT`` (900)         seconds sign-in stays locked

The settings helpers have no Django imports; :class:`LoginLimiter` needs
Django (it is only used inside the Django apps).
"""

from __future__ import annotations

import ipaddress
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

SCOPE_IP = "ip"
SCOPE_ACCOUNT = "account"
KEY_LENGTH = 191

DEFAULTS = {"MAX_FAILURES": 5, "IP_MAX_FAILURES": 20, "WINDOW": 900, "LOCKOUT": 900}

AuditHook = Callable[[str, str, str, str, dict[str, object]], None]


def env_int(name: str, default: int, environ: Mapping[str, str] | None = None) -> int:
    env = os.environ if environ is None else environ
    try:
        return max(0, int(env.get(name, "") or default))
    except ValueError:
        return default


def _setting(prefixes: Sequence[str], name: str, environ: Mapping[str, str]) -> int:
    for prefix in prefixes:
        if environ.get(prefix + name, ""):
            return env_int(prefix + name, DEFAULTS[name], environ)
    return DEFAULTS[name]


@dataclass(frozen=True)
class Limits:
    account_failures: int
    ip_failures: int
    window: timedelta
    lockout: timedelta

    @classmethod
    def from_env(cls, prefixes: Sequence[str], environ: Mapping[str, str] | None = None) -> Limits:
        env = os.environ if environ is None else environ
        return cls(
            account_failures=_setting(prefixes, "MAX_FAILURES", env),
            ip_failures=_setting(prefixes, "IP_MAX_FAILURES", env),
            window=timedelta(seconds=_setting(prefixes, "WINDOW", env)),
            lockout=timedelta(seconds=_setting(prefixes, "LOCKOUT", env)),
        )

    def maximum(self, scope: str) -> int:
        return self.ip_failures if scope == SCOPE_IP else self.account_failures


def client_ip(meta: Mapping[str, Any], environ: Mapping[str, str] | None = None) -> str:
    """The client address from a request's ``META``; with ``WG_NUM_PROXIES=N`` the
    N-th address from the right of ``X-Forwarded-For`` (the one the nearest
    trusted proxy saw)."""
    remote = str(meta.get("REMOTE_ADDR", "") or "")
    proxies = env_int("WG_NUM_PROXIES", 0, environ)
    forwarded = str(meta.get("HTTP_X_FORWARDED_FOR", "") or "")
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


def minutes_left(until: datetime, now: datetime) -> int:
    return max(1, math.ceil((until - now).total_seconds() / 60))


def _keys(ip: str, username: str) -> list[tuple[str, str]]:
    keys = [(SCOPE_IP, ip[:KEY_LENGTH])]
    if account_key(username):
        keys.append((SCOPE_ACCOUNT, account_key(username)))
    return keys


class LoginLimiter:
    """Counts failures in ``model`` and locks per IP address and per account.

    ``label`` names the sign-in in audit actions (``<label>.login_failed``,
    ``<label>.login_locked``, ``<label>.login_blocked``); ``audit`` receives
    ``(action, username, ip, description, metadata)``.
    """

    def __init__(self, model: Any, *, label: str, prefixes: Sequence[str], audit: AuditHook) -> None:
        self.model = model
        self.label = label
        self.prefixes = tuple(prefixes)
        self.audit = audit

    def limits(self) -> Limits:
        return Limits.from_env(self.prefixes)

    @staticmethod
    def _now() -> datetime:
        from django.utils import timezone

        return timezone.now()

    def locked_until(self, ip: str, username: str, *, now: datetime | None = None) -> datetime | None:
        """When the lockout of this address or account ends (``None``: not locked)."""
        now = now or self._now()
        limits = self.limits()
        latest = None
        for scope, key in _keys(ip, username):
            if not limits.maximum(scope):
                continue
            row = self.model.objects.filter(scope=scope, key=key, locked_until__gt=now).first()
            if row is not None and (latest is None or row.locked_until > latest):
                latest = row.locked_until
        return latest

    def record_failure(self, ip: str, username: str) -> datetime | None:
        """Count one failed sign-in; returns the lockout end when this one locks."""
        from django.db import transaction

        now = self._now()
        limits = self.limits()
        locked: datetime | None = None
        with transaction.atomic():
            # Rows nobody failed on for a whole window are forgotten.
            self.model.objects.filter(last_failure_at__lt=now - limits.window, locked_until__isnull=True).delete()
            for scope, key in _keys(ip, username):
                maximum = limits.maximum(scope)
                if not maximum:
                    continue
                row, _ = self.model.objects.select_for_update().get_or_create(scope=scope, key=key)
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
                    self.audit(
                        f"{self.label}.login_locked",
                        username,
                        ip,
                        f"Sign-in locked for this {scope} after {maximum} failed attempts.",
                        {"scope": scope, "locked_until": row.locked_until.isoformat()},
                    )
                row.save()
        self.audit(f"{self.label}.login_failed", username, ip, "Failed sign-in.", {})
        return locked

    def record_success(self, ip: str, username: str) -> None:
        for scope, key in _keys(ip, username):
            self.model.objects.filter(scope=scope, key=key).delete()

    def blocked(self, ip: str, username: str) -> None:
        self.audit(f"{self.label}.login_blocked", username, ip, "Sign-in refused during a lockout.", {})

    def unlock(self, *, username: str = "", ip: str = "", everything: bool = False) -> int:
        if everything:
            count, _ = self.model.objects.all().delete()
            return int(count)
        keys = []
        if username:
            keys.append((SCOPE_ACCOUNT, account_key(username)))
        if ip:
            keys.append((SCOPE_IP, ip))
        total = 0
        for scope, key in keys:
            count, _ = self.model.objects.filter(scope=scope, key=key).delete()
            total += int(count)
        return total
