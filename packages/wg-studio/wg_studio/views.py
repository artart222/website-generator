"""Studio views. Every page needs the owner; every change is a POST with CSRF."""

from __future__ import annotations

from urllib.parse import urlencode

from core.content_files import FrontMatterError
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import content, nav
from .auth import STUDIO_LANGUAGES, owner_required, with_language
from .forms import EntryForm, NewEntryForm, OwnerLoginForm
from .sitefiles import load_site_config


def studio_context(request: HttpRequest, **extra: object) -> dict[str, object]:
    extra.setdefault("site", load_site_config())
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


# -- 3.2 pages and posts -------------------------------------------------------


def _entry_initial(meta: dict[str, object], body: str, digest: str) -> dict[str, object]:
    import yaml

    extra = {key: value for key, value in meta.items() if key not in content.KNOWN_FIELDS}
    date = meta.get("date")
    return {
        "title": meta.get("title", ""),
        "slug": meta.get("slug", ""),
        "summary": meta.get("summary", "") or "",
        "date": str(date) if date else "",
        "draft": meta.get("draft") is True or str(meta.get("draft")).lower() == "true",
        "extra": yaml.safe_dump(extra, allow_unicode=True, sort_keys=False) if extra else "",
        "body": body,
        "fingerprint": digest,
    }


@owner_required
def content_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    groups = [(col, content.entries(site, col)) for col in content.collections(site)]
    form = NewEntryForm(choices=[(col.name, col.name) for col, _entries in groups])
    return render(
        request, "wg_studio/content_list.html", studio_context(request, site=site, groups=groups, form=form)
    )


@owner_required
@require_POST
def content_new(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    cols = {col.name: col for col in content.collections(site)}
    form = NewEntryForm(request.POST, choices=[(name, name) for name in cols])
    if form.is_valid():
        try:
            file = content.create(
                site, cols[form.cleaned_data["collection"]], form.cleaned_data["title"], form.cleaned_data["slug"]
            )
        except content.ContentError as exc:
            if str(exc) == "exists":
                messages.error(request, _("A file with this address already exists. Choose another slug."))
            else:
                messages.error(request, _("Choose a title with letters or digits."))
        else:
            messages.success(request, _("Created. Write the text, then save."))
            rel = file.resolve().relative_to(site.root.resolve()).as_posix()
            return redirect(f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}")
    else:
        messages.error(request, _("Fill in the title and choose a collection."))
    return redirect("wg_studio:content")


@owner_required
def content_edit(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    rel = request.GET.get("file", "")
    try:
        collection, file = content.resolve(site, rel)
        meta, body, digest = content.read(file)
    except (content.ContentError, OSError, UnicodeDecodeError):
        raise Http404 from None
    except FrontMatterError:
        messages.error(request, _("The front matter of this file is not valid YAML. Fix it in a text editor."))
        return redirect("wg_studio:content")

    preview = ""
    if request.method == "POST":
        form = EntryForm(request.POST)
        if form.is_valid():
            if request.POST.get("action") == "preview":
                preview = content.render_preview(form.cleaned_data["body"])
            else:
                try:
                    content.save(
                        file, form.front_matter(meta), form.cleaned_data["body"], form.cleaned_data["fingerprint"]
                    )
                except content.ContentError:
                    messages.error(
                        request,
                        _("This file was changed somewhere else after you opened it. Copy your text, reload and try again."),
                    )
                else:
                    messages.success(request, _("Saved. Build the site to see it on the pages."))
                    return redirect(f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}")
    else:
        form = EntryForm(initial=_entry_initial(meta, body, digest))
    return render(
        request,
        "wg_studio/content_edit.html",
        studio_context(request, site=site, form=form, rel=rel, collection=collection, preview=preview),
    )
