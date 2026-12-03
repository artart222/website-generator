"""Studio views. Every page needs the owner; every change is a POST with CSRF."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import nav
from .auth import STUDIO_LANGUAGES, owner_required, with_language
from .forms import OwnerLoginForm
from .sitefiles import load_site_config


def studio_context(request: HttpRequest, **extra: object) -> dict[str, object]:
    return {"sections": nav.sections(), "shop_enabled": nav.shop_enabled(), **extra}


login = with_language(
    auth_views.LoginView.as_view(
        template_name="wg_studio/login.html",
        authentication_form=OwnerLoginForm,
        redirect_authenticated_user=False,
        next_page=reverse_lazy("wg_studio:dashboard"),
    )
)


@require_POST
def logout(request: HttpRequest) -> HttpResponse:
    from django.contrib.auth import logout as auth_logout

    auth_logout(request)
    return redirect("wg_studio:login")


def set_language(request: HttpRequest) -> HttpResponse:
    """Switch the panel language (POST only; the choice lives in a cookie)."""
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    language = request.POST.get("language", "")
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        target = reverse("wg_studio:dashboard")
    response = redirect(target)
    if language in STUDIO_LANGUAGES:
        response.set_cookie(
            settings.LANGUAGE_COOKIE_NAME,
            language,
            max_age=365 * 24 * 3600,
            samesite="Lax",
            secure=request.is_secure(),
        )
    return response


@owner_required
def dashboard(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    return render(request, "wg_studio/dashboard.html", studio_context(request, site=site))
