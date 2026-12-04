"""Studio roles and the language every studio page is shown in.

Three roles, each a Django group:

* **owner** (``studio_owner``; a superuser counts as one): everything,
  including the shop setup, the site and theme, backups, publishing and the
  users;
* **editor** (``studio_editor``): pages and posts, images, the trash and
  building a preview, but not publishing;
* **order manager** (``studio_orders``): the orders only.

Views ask for a *capability* (``content``, ``orders`` or ``owner``), not a
role, so a role can change what it may do in one place (:data:`ROLE_CAPABILITIES`).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import wraps
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.views import redirect_to_login
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import translation
from django.utils.translation import gettext_lazy as _

OWNER_GROUP = "studio_owner"
EDITOR_GROUP = "studio_editor"
ORDERS_GROUP = "studio_orders"

ROLE_OWNER = "owner"
ROLE_EDITOR = "editor"
ROLE_ORDERS = "orders"
ROLE_GROUPS = {ROLE_OWNER: OWNER_GROUP, ROLE_EDITOR: EDITOR_GROUP, ROLE_ORDERS: ORDERS_GROUP}
ROLE_LABELS = {ROLE_OWNER: _("Owner"), ROLE_EDITOR: _("Editor"), ROLE_ORDERS: _("Order manager")}

CAP_CONTENT = "content"
CAP_ORDERS = "orders"
CAP_OWNER = "owner"
ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    ROLE_OWNER: frozenset({CAP_CONTENT, CAP_ORDERS, CAP_OWNER}),
    ROLE_EDITOR: frozenset({CAP_CONTENT}),
    ROLE_ORDERS: frozenset({CAP_ORDERS}),
}
STUDIO_LANGUAGES = ("fa", "en")


def default_language() -> str:
    """Persian unless ``WG_STUDIO_LANGUAGE=en``."""
    language = os.environ.get("WG_STUDIO_LANGUAGE", "fa").strip().lower()
    return language if language in STUDIO_LANGUAGES else "fa"


def request_language(request: HttpRequest) -> str:
    """The language chosen with the switcher (a cookie), else the default.

    The browser's Accept-Language is ignored on purpose: the panel is Persian
    first for every seller, whatever their browser says.
    """
    chosen = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
    return chosen if chosen in STUDIO_LANGUAGES else default_language()


def studio_role(user: Any) -> str | None:
    """The user's studio role (owner beats editor beats order manager), or None."""
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return None
    if getattr(user, "is_superuser", False):
        return ROLE_OWNER
    names = set(user.groups.filter(name__in=ROLE_GROUPS.values()).values_list("name", flat=True))
    for role, group in ROLE_GROUPS.items():
        if group in names:
            return role
    return None


def can(user: Any, capability: str) -> bool:
    role = studio_role(user)
    return role is not None and capability in ROLE_CAPABILITIES[role]


def is_owner(user: Any) -> bool:
    """The owner (or a superuser), active."""
    return studio_role(user) == ROLE_OWNER


def is_studio_user(user: Any) -> bool:
    """Anyone with a studio role may sign in."""
    return studio_role(user) is not None


def with_language(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """Render ``view`` in the studio language (also for anonymous pages)."""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        language = request_language(request)
        with translation.override(language):
            request.LANGUAGE_CODE = language
            response = view(request, *args, **kwargs)
            render = getattr(response, "render", None)
            if callable(render) and not getattr(response, "is_rendered", True):
                response = render()
        response.headers.setdefault("Content-Language", language)
        return response

    return wrapper


def role_required(capability: str) -> Callable[[Callable[..., HttpResponse]], Callable[..., HttpResponse]]:
    """Studio pages: signed out (or no role) goes to the login page; a role
    without ``capability`` gets a 403 page."""

    def decorator(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            if not is_studio_user(request.user):
                return redirect_to_login(request.get_full_path(), "wg_studio:login")
            if not can(request.user, capability):
                from .views import studio_context

                return render(request, "wg_studio/forbidden.html", studio_context(request), status=403)
            return view(request, *args, **kwargs)

        return with_language(wrapper)

    return decorator


owner_required = role_required(CAP_OWNER)
content_required = role_required(CAP_CONTENT)
orders_required = role_required(CAP_ORDERS)


def studio_required(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """Any signed-in studio user (the dashboard)."""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not is_studio_user(request.user):
            return redirect_to_login(request.get_full_path(), "wg_studio:login")
        return view(request, *args, **kwargs)

    return with_language(wrapper)


def set_role(user: Any, role: str) -> None:
    """Give ``user`` exactly one studio role."""
    if role not in ROLE_GROUPS:
        raise ValueError(role)
    user.groups.remove(*Group.objects.filter(name__in=ROLE_GROUPS.values()))
    group, _created = Group.objects.get_or_create(name=ROLE_GROUPS[role])
    user.groups.add(group)


def active_owner_count() -> int:
    """Active owners and superusers (the last one cannot be demoted or turned off)."""
    owners = Q(is_superuser=True) | Q(groups__name=OWNER_GROUP)
    return int(get_user_model().objects.filter(owners, is_active=True).distinct().count())


def make_owner(username: str, password: str, email: str = "") -> tuple[Any, bool]:
    """Create (or update) the owner account. Returns ``(user, created)``."""
    user_model = get_user_model()
    user, created = user_model.objects.get_or_create(username=username, defaults={"email": email})
    user.is_active = True
    user.set_password(password)
    user.save()
    set_role(user, ROLE_OWNER)
    return user, created
