"""Sign-in attempt limit for the runtime's Django ``/admin/``.

The same design and engine as the studio sign-in (:mod:`wg_contracts.login_limits`):
failed sign-ins are counted per IP address and per account in the database;
after too many within the window, sign-in is refused (HTTP 429) for the
lockout time, even with the right password. Settings, each falling back to
the studio's ``WG_STUDIO_LOGIN_*`` value and then to the default:

``WG_ADMIN_LOGIN_MAX_FAILURES`` (5), ``WG_ADMIN_LOGIN_IP_MAX_FAILURES`` (20),
``WG_ADMIN_LOGIN_WINDOW`` (900 s), ``WG_ADMIN_LOGIN_LOCKOUT`` (900 s); ``0``
turns a limit off. Failures, lockouts and refused attempts go to the
``wg_runtime.security`` logger and the audit log. ``manage.py admin_unlock
--user NAME`` (or ``--ip``, ``--all``) lifts a lockout.
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib import admin
from django.http import HttpRequest, HttpResponse
from django.template.response import TemplateResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from wg_contracts import login_limits

from .audit import log_audit_event
from .models import AdminLoginThrottle

logger = logging.getLogger("wg_runtime.security")

PREFIXES = ("WG_ADMIN_LOGIN_", "WG_STUDIO_LOGIN_")


def audit(action: str, username: str, ip: str, description: str, metadata: dict[str, object]) -> None:
    level = logging.WARNING if action != "admin.login_failed" else logging.INFO
    logger.log(level, "%s user=%r ip=%s %s", action, username[:150], ip, metadata or "")
    log_audit_event(
        action=action,
        actor=username[:150],
        description=f"Admin: {description}",
        metadata={"source": "admin", "ip": ip, **metadata},
    )


limiter = login_limits.LoginLimiter(AdminLoginThrottle, label="admin", prefixes=PREFIXES, audit=audit)


def _locked_response(request: HttpRequest, until: Any) -> HttpResponse:
    from django.contrib.admin.forms import AdminAuthenticationForm
    from django.forms.utils import ErrorDict

    minutes = login_limits.minutes_left(until, timezone.now())
    form = AdminAuthenticationForm(request, data=request.POST)
    # Locked: the password is not even checked.
    form._errors = ErrorDict()
    form.cleaned_data = {}
    form.add_error(None, _("Too many failed sign-ins. Try again in %(minutes)s minutes.") % {"minutes": minutes})
    context = {
        **admin.site.each_context(request),
        "title": _("Log in"),
        "subtitle": None,
        "app_path": request.get_full_path(),
        "username": request.user.get_username(),
        "form": form,
    }
    return TemplateResponse(request, admin.site.login_template or "admin/login.html", context, status=429)


@never_cache
@csrf_protect
def login(request: HttpRequest, extra_context: dict[str, Any] | None = None) -> HttpResponse:
    """``admin.site.login`` with the per-IP and per-account attempt limit."""
    if request.method != "POST":
        return admin.site.login(request, extra_context)
    ip = login_limits.client_ip(request.META)
    username = str(request.POST.get("username", ""))
    until = limiter.locked_until(ip, username)
    if until is not None:
        limiter.blocked(ip, username)
        return _locked_response(request, until)
    response = admin.site.login(request, extra_context)
    if response.status_code in (301, 302, 303):
        limiter.record_success(ip, username)
        return response
    if username and request.POST.get("password"):
        until = limiter.record_failure(ip, username)
        if until is not None:
            return _locked_response(request, until)
    return response
