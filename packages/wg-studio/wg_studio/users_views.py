"""Studio users: roles, invites and the activity log (Phase 5).

The owner invites people with a one-time link (valid for
:data:`INVITE_DAYS` days) and a role, changes roles and turns accounts off
or on. Accounts are never deleted, so the activity log keeps its names. The
last active owner cannot be demoted or turned off, and nobody changes their
own role or account here. Accepting an invite is limited like signing in.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import throttle
from .audit import record
from .auth import (
    ROLE_GROUPS,
    ROLE_LABELS,
    ROLE_OWNER,
    active_owner_count,
    owner_required,
    set_role,
    studio_role,
    with_language,
)
from .forms import AccountForm, InviteForm, RoleForm
from .models import StudioAuditEvent, StudioInvite
from .money import when
from .views import _locked_message, studio_context

INVITE_DAYS = 7
INVITE_THROTTLE_KEY = "studio-invite"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _studio_users() -> list[Any]:
    user_model = get_user_model()
    members = Q(groups__name__in=ROLE_GROUPS.values()) | Q(is_superuser=True)
    return list(user_model.objects.filter(members).distinct().order_by("username"))


def _users_page(request: HttpRequest, *, form: InviteForm | None = None, new_link: str = "", status: int = 200) -> HttpResponse:
    now = timezone.now()
    rows = []
    for user in _studio_users():
        role = ROLE_OWNER if user.is_superuser else _group_role(user)
        rows.append({
            "user": user, "role": role, "role_label": ROLE_LABELS.get(role, ""),
            "last_login": when(user.last_login) if user.last_login else "",
            "is_self": user.pk == request.user.pk, "form": RoleForm(initial={"role": role}, prefix=f"u{user.pk}"),
        })
    invites = [
        {"invite": invite, "role_label": ROLE_LABELS.get(invite.role, invite.role), "expires": when(invite.expires_at)}
        for invite in StudioInvite.objects.filter(used_at__isnull=True, revoked_at__isnull=True, expires_at__gt=now)
    ]
    return render(
        request,
        "wg_studio/users.html",
        studio_context(request, rows=rows, invites=invites, form=form or InviteForm(), new_link=new_link,
                       invite_days=INVITE_DAYS),
        status=status,
    )


def _group_role(user: Any) -> str:
    names = set(user.groups.values_list("name", flat=True))
    for role, group in ROLE_GROUPS.items():
        if group in names:
            return role
    return ""


@owner_required
def user_list(request: HttpRequest) -> HttpResponse:
    return _users_page(request)


@owner_required
@require_POST
def invite_create(request: HttpRequest) -> HttpResponse:
    form = InviteForm(request.POST)
    if not form.is_valid():
        return _users_page(request, form=form, status=400)
    token = secrets.token_urlsafe(32)
    invite = StudioInvite.objects.create(
        token_hash=_hash(token), role=form.cleaned_data["role"], note=form.cleaned_data["note"],
        created_by=request.user.get_username(), expires_at=timezone.now() + timedelta(days=INVITE_DAYS),
    )
    record(request, "studio.invite_create", f"Invited a new {invite.role} ({invite.note or 'no note'}).",
           {"invite": invite.pk, "role": invite.role})
    link = request.build_absolute_uri(reverse("wg_studio:invite_accept", args=[token]))
    # Shown once on this page; only a hash is stored.
    return _users_page(request, new_link=link)


@owner_required
@require_POST
def invite_revoke(request: HttpRequest, pk: int) -> HttpResponse:
    invite = get_object_or_404(StudioInvite, pk=pk, used_at__isnull=True, revoked_at__isnull=True)
    invite.revoked_at = timezone.now()
    invite.save(update_fields=["revoked_at"])
    record(request, "studio.invite_revoke", f"Cancelled the invite for a {invite.role}.", {"invite": invite.pk})
    messages.success(request, _("Invite cancelled. The link no longer works."))
    return redirect("wg_studio:users")


def _guard(request: HttpRequest, user: Any, *, removes_owner: bool) -> str:
    if user.pk == request.user.pk:
        return str(_("You cannot change your own account here."))
    if removes_owner and studio_role(user) == ROLE_OWNER and active_owner_count() <= 1:
        return str(_("The studio needs at least one active owner."))
    return ""


@owner_required
@require_POST
def user_role(request: HttpRequest, pk: int) -> HttpResponse:
    user = get_object_or_404(get_user_model(), pk=pk)
    form = RoleForm(request.POST, prefix=f"u{pk}")
    if not form.is_valid():
        messages.error(request, _("Choose one of the roles."))
        return redirect("wg_studio:users")
    role = form.cleaned_data["role"]
    if user.is_superuser:
        messages.error(request, _("A superuser is always an owner. Change it in the Django admin."))
        return redirect("wg_studio:users")
    problem = _guard(request, user, removes_owner=role != ROLE_OWNER)
    if problem:
        messages.error(request, problem)
        return redirect("wg_studio:users")
    before = studio_role(user) or ""
    set_role(user, role)
    record(request, "studio.user_role", f"Changed {user.get_username()} from {before or '-'} to {role}.",
           {"user": user.get_username(), "from": before, "to": role})
    messages.success(request, _("Role changed."))
    return redirect("wg_studio:users")


@owner_required
@require_POST
def user_active(request: HttpRequest, pk: int) -> HttpResponse:
    user = get_object_or_404(get_user_model(), pk=pk)
    if user.is_superuser or not _group_role(user):
        messages.error(request, _("Only studio accounts can be turned on or off here."))
        return redirect("wg_studio:users")
    problem = _guard(request, user, removes_owner=user.is_active)
    if problem:
        messages.error(request, problem)
        return redirect("wg_studio:users")
    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    record(request, "studio.user_active",
           f"Turned {user.get_username()} {'on' if user.is_active else 'off'}.",
           {"user": user.get_username(), "active": user.is_active})
    messages.success(request, _("Account turned on.") if user.is_active else _("Account turned off. They are signed out."))
    return redirect("wg_studio:users")


@with_language
def invite_accept(request: HttpRequest, token: str) -> HttpResponse:
    """Anyone with the link: choose a user name and password, get the role."""
    from django.contrib.auth import login as auth_login

    ip = throttle.client_ip(request)
    until = throttle.locked_until(ip, INVITE_THROTTLE_KEY)
    if until is not None:
        throttle.blocked(ip, INVITE_THROTTLE_KEY)
        return render(request, "wg_studio/invite.html", studio_context(request, error=_locked_message(until)), status=429)
    invite = StudioInvite.objects.filter(
        token_hash=_hash(token), used_at__isnull=True, revoked_at__isnull=True, expires_at__gt=timezone.now()
    ).first()
    if invite is None:
        until = throttle.record_failure(ip, INVITE_THROTTLE_KEY)
        error = _locked_message(until) if until else _("This invite link is not valid. It may have expired or been used already; ask the owner for a new one.")
        return render(request, "wg_studio/invite.html", studio_context(request, error=error), status=429 if until else 404)
    form = AccountForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = get_user_model().objects.create_user(
            username=form.cleaned_data["username"], password=form.cleaned_data["password1"]
        )
        set_role(user, invite.role)
        invite.used_at = timezone.now()
        invite.used_by = user.get_username()
        invite.save(update_fields=["used_at", "used_by"])
        throttle.record_success(ip, INVITE_THROTTLE_KEY)
        auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        record(request, "studio.invite_accept", f"{user.get_username()} joined as {invite.role}.",
               {"invite": invite.pk, "role": invite.role})
        messages.success(request, _("Welcome. Your account is ready."))
        return redirect("wg_studio:dashboard")
    return render(
        request, "wg_studio/invite.html",
        studio_context(request, form=form, invite_role=ROLE_LABELS.get(invite.role, invite.role)),
    )


@owner_required
def activity(request: HttpRequest) -> HttpResponse:
    actor = request.GET.get("actor", "").strip()
    events = StudioAuditEvent.objects.all()
    if actor:
        events = events.filter(actor=actor)
    rows = [{"event": event, "time": when(event.timestamp)} for event in events[:200]]
    actors = sorted(set(StudioAuditEvent.objects.exclude(actor="").values_list("actor", flat=True)))
    return render(request, "wg_studio/activity.html", studio_context(request, rows=rows, actor=actor, actors=actors))
