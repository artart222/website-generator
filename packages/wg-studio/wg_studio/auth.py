"""One owner role, and the language every studio page is shown in."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import wraps
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.views import redirect_to_login
from django.http import HttpRequest, HttpResponse
from django.utils import translation

OWNER_GROUP = "studio_owner"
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


def is_owner(user: Any) -> bool:
    """The studio has one role: the owner (or a superuser)."""
    if not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    return bool(user.groups.filter(name=OWNER_GROUP).exists())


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


def owner_required(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """Studio pages: signed-in owner only; everyone else goes to the login page."""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        if not is_owner(request.user):
            return redirect_to_login(request.get_full_path(), "wg_studio:login")
        return view(request, *args, **kwargs)

    return with_language(wrapper)


def make_owner(username: str, password: str, email: str = "") -> tuple[Any, bool]:
    """Create (or update) the owner account. Returns ``(user, created)``."""
    user_model = get_user_model()
    user, created = user_model.objects.get_or_create(username=username, defaults={"email": email})
    user.is_active = True
    user.set_password(password)
    user.save()
    group, _ = Group.objects.get_or_create(name=OWNER_GROUP)
    user.groups.add(group)
    return user, created
