"""Studio views. Every page needs the owner; every change is a POST with CSRF."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import quote, urlencode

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
from wg_contracts.l10n import localize_digits

from . import content, nav, setup, throttle
from .auth import (
    STUDIO_LANGUAGES,
    content_required,
    owner_required,
    studio_required,
    with_language,
)
from .forms import (
    EntryForm,
    ImageUploadForm,
    NewEntryForm,
    OwnerLoginForm,
    OwnerSetupForm,
    SiteSettingsForm,
    ThemeTokensForm,
)
from .money import panel_locale
from .sitefiles import SiteInfo, load_site_config


def studio_context(request: HttpRequest, **extra: object) -> dict[str, object]:
    from .auth import CAP_OWNER, ROLE_LABELS, can, studio_role

    extra.setdefault("site", load_site_config())
    role = studio_role(request.user)
    return {
        "sections": nav.sections(request.user),
        "shop_enabled": nav.shop_enabled(),
        "role": role,
        "role_label": ROLE_LABELS.get(role or "", ""),
        "is_owner": can(request.user, CAP_OWNER),
        **extra,
    }


def _locked_message(until: datetime) -> str:
    minutes = str(localize_digits(throttle.minutes_left(until), panel_locale().digits))
    return str(_("Too many failed sign-ins. Try again in %(minutes)s minutes.") % {"minutes": minutes})


class StudioLoginView(auth_views.LoginView):
    """The owner's sign-in, limited per IP address and per account (see ``throttle``)."""

    template_name = "wg_studio/login.html"
    authentication_form = OwnerLoginForm
    redirect_authenticated_user = False
    next_page = reverse_lazy("wg_studio:dashboard")

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        ip = throttle.client_ip(request)
        username = str(request.POST.get("username", ""))
        until = throttle.locked_until(ip, username)
        if until is not None:
            # Locked: the password is not even checked.
            throttle.blocked(ip, username)
            form = self.get_form()
            form.add_error(None, _locked_message(until))
            return self.render_to_response(self.get_context_data(form=form), status=429)
        response = super().post(request, *args, **kwargs)
        if response.status_code in (301, 302, 303):
            throttle.record_success(ip, username)
            from .audit import record
            from .auth import studio_role

            record(
                request, "studio.login", "Signed in to the studio.",
                {"role": studio_role(request.user) or ""}, runtime=False,
            )
        return response

    def form_invalid(self, form: Any) -> HttpResponse:
        request = self.request
        username = str(request.POST.get("username", ""))
        if username and request.POST.get("password"):
            until = throttle.record_failure(throttle.client_ip(request), username)
            if until is not None:
                form.errors.pop("__all__", None)
                form.add_error(None, _locked_message(until))
                return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().form_invalid(form)


    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context: dict[str, Any] = super().get_context_data(**kwargs)
        context["needs_setup"] = setup.needs_setup()
        return context


login = with_language(StudioLoginView.as_view())


@with_language
def first_run(request: HttpRequest) -> HttpResponse:
    """First run: create the owner with the setup code (see ``setup``)."""
    from django.contrib.auth import login as auth_login

    from .auth import make_owner

    if not setup.needs_setup():
        return redirect("wg_studio:login")
    ip = throttle.client_ip(request)
    form = OwnerSetupForm(request.POST or None)
    status = 200
    if request.method == "POST":
        until = throttle.locked_until(ip, setup.THROTTLE_KEY)
        if until is not None:
            throttle.blocked(ip, setup.THROTTLE_KEY)
            form.is_valid()
            form.errors.clear()  # locked: say only that
            form.add_error(None, _locked_message(until))
            status = 429
        elif not setup.code_matches(str(request.POST.get("code", ""))):
            until = throttle.record_failure(ip, setup.THROTTLE_KEY)
            form.is_valid()
            if until is not None:
                form.errors.clear()
                form.add_error(None, _locked_message(until))
                status = 429
            else:
                form.add_error("code", _("This setup code is not right."))
                status = 400
        elif form.is_valid():
            throttle.record_success(ip, setup.THROTTLE_KEY)
            user, _created = make_owner(form.cleaned_data["username"], form.cleaned_data["password1"])
            throttle.audit(
                "studio.owner_created",
                user.username,
                ip,
                "owner created with the first-run setup",
                {},
            )
            auth_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, _("The studio is yours. Keep your password somewhere safe."))
            return redirect("wg_studio:dashboard")
        else:
            status = 400
    return render(request, "wg_studio/setup.html", studio_context(request, form=form), status=status)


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


@studio_required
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


@content_required
def content_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    groups = [(col, content.entries(site, col)) for col in content.collections(site)]
    form = NewEntryForm(choices=[(col.name, col.name) for col, _entries in groups])
    return render(
        request, "wg_studio/content_list.html", studio_context(request, site=site, groups=groups, form=form)
    )


@content_required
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
            studio_audit(request, "studio.content_create", f"Created {rel}.", {"file": rel})
            return redirect(f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}")
    else:
        messages.error(request, _("Fill in the title and choose a collection."))
    return redirect("wg_studio:content")


@content_required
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

    from . import media_views  # it imports this module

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
                    studio_audit(request, "studio.content_save", f"Saved {rel}.", {"file": rel})
                    messages.success(request, _("Saved. Build the site to see it on the pages."))
                    return redirect(f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}")
    else:
        form = EntryForm(initial=_entry_initial(meta, body, digest))
    return render(
        request,
        "wg_studio/content_edit.html",
        studio_context(
            request, site=site, form=form, rel=rel, collection=collection, preview=preview,
            image_form=ImageUploadForm(initial={"fingerprint": digest}), image_rel=quote(rel, safe=""),
            image_for_product=media_views.is_product(collection, meta), limit=media_views.limit_text(),
        ),
    )


def studio_audit(request: HttpRequest, action: str, description: str, metadata: dict[str, object]) -> None:
    """Record a studio action in the studio's activity log (and the shop's audit log)."""
    from .audit import record

    record(request, action, description, metadata)


def confirm_page(request: HttpRequest, **context: object) -> HttpResponse:
    """The page that asks before something is deleted (the change itself is a POST)."""
    return render(request, "wg_studio/confirm.html", studio_context(request, **context))


@content_required
def content_delete(request: HttpRequest) -> HttpResponse:
    """Move a page or post to the trash (GET asks, POST moves)."""
    from . import trash

    site = load_site_config()
    rel = (request.POST if request.method == "POST" else request.GET).get("file", "")
    try:
        _collection, file = content.resolve(site, rel)
    except content.ContentError:
        raise Http404 from None
    if not file.is_file():
        raise Http404
    if request.method != "POST":
        return confirm_page(
            request,
            heading=_("Move to trash?"),
            text=_("“%(file)s” will be removed from the site at the next build. You can put it back from the trash.")
            % {"file": rel},
            action=reverse("wg_studio:content_delete"),
            fields={"file": rel},
            button=_("Move to trash"),
            cancel=f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}",
        )
    item = trash.move_to_trash(site, file, kind="content", actor=request.user.get_username())
    studio_audit(request, "studio.content_trash", f"Moved {rel} to the studio trash.", {"file": rel, "trash_id": item.id})
    messages.success(request, _("Moved to the trash. Build the site to remove it from the pages."))
    return redirect("wg_studio:content")


# -- trash ----------------------------------------------------------------------


@content_required
def trash_list(request: HttpRequest) -> HttpResponse:
    from . import trash
    from .money import when

    rows = [{"item": item, "when": when(item.deleted_when)} for item in trash.items()]
    return render(request, "wg_studio/trash.html", studio_context(request, rows=rows))


@content_required
@require_POST
def trash_restore(request: HttpRequest, item_id: str) -> HttpResponse:
    from . import trash

    site: SiteInfo = load_site_config()
    try:
        target = trash.restore(site, item_id)
    except trash.TrashError as exc:
        if str(exc) == "exists":
            messages.error(request, _("A file with the same name is there now. Rename or delete it first."))
        else:
            messages.error(request, _("This item is no longer in the trash."))
        return redirect("wg_studio:trash")
    rel = target.relative_to(site.root.resolve()).as_posix()
    studio_audit(request, "studio.trash_restore", f"Restored {rel} from the studio trash.", {"file": rel, "trash_id": item_id})
    messages.success(request, _("Put back. Build the site to show it again."))
    return redirect("wg_studio:trash")


@content_required
def trash_purge(request: HttpRequest, item_id: str) -> HttpResponse:
    """Delete one trash item for good (GET asks, POST deletes)."""
    from . import trash

    try:
        item = trash.get(item_id)
    except trash.TrashError:
        raise Http404 from None
    if request.method != "POST":
        return confirm_page(
            request,
            heading=_("Delete for good?"),
            text=_("“%(file)s” will be deleted and cannot be put back. Backups downloaded before it was deleted still have it.")
            % {"file": item.rel},
            action=reverse("wg_studio:trash_purge", args=[item.id]),
            fields={},
            button=_("Delete for good"),
            cancel=reverse("wg_studio:trash"),
        )
    trash.purge(item_id)
    studio_audit(request, "studio.trash_purge", f"Deleted {item.rel} from the studio trash.", {"file": item.rel, "trash_id": item_id})
    messages.success(request, _("Deleted for good."))
    return redirect("wg_studio:trash")


# -- 3.5 site and theme settings ----------------------------------------------


@owner_required
def theme_settings(request: HttpRequest) -> HttpResponse:
    from . import theme as theme_files

    site = load_site_config()
    if site.error:
        return redirect("wg_studio:dashboard")
    info = theme_files.theme_info(site)
    site_cfg: dict[str, object] = theme_files.mapping(site.data.get("site"))
    themes = theme_files.themes(site)
    site_form = SiteSettingsForm(
        request.POST if request.POST.get("action") == "site" else None,
        themes=themes,
        languages=[str(site_cfg.get("language") or "")],
        initial={
            "name": site_cfg.get("name", ""),
            "language": site_cfg.get("language", "fa"),
            "direction": site_cfg.get("direction", "auto"),
            "currency_display": site_cfg.get("currency_display", "auto"),
            "theme": info.name,
        },
    )
    tokens_form = ThemeTokensForm(
        request.POST if request.POST.get("action") == "tokens" else None,
        presets=info.presets(),
        tokens=info.token_values(),
        initial={"preset": info.settings.get("preset", "default")},
    )
    if request.method == "POST":
        from .yamledit import YamlEditError

        action = request.POST.get("action")
        try:
            if action == "site" and site_form.is_valid():
                theme_files.save_site_settings(site, site_form.cleaned_data)
                messages.success(request, _("Site settings saved. Build the site to apply them."))
                return redirect("wg_studio:theme")
            if action == "tokens" and tokens_form.is_valid():
                theme_files.save_theme_settings(info, tokens_form.cleaned_data["preset"], tokens_form.tokens())
                messages.success(request, _("Theme settings saved. Build the site to apply them."))
                return redirect("wg_studio:theme")
        except YamlEditError:
            messages.error(request, _("The YAML file could not be read for editing. Fix it in a text editor; nothing was saved."))
            return redirect("wg_studio:theme")
        if action == "eject":
            try:
                theme_files.eject(info, request.POST.get("target", ""))
            except (ValueError, FileNotFoundError, FileExistsError):
                messages.error(request, _("That theme file cannot be copied."))
            else:
                messages.success(request, _("Copied to site-theme/. Edit it there with a text editor."))
            return redirect("wg_studio:theme")
    return render(
        request,
        "wg_studio/theme.html",
        studio_context(request, site=site, info=info, site_form=site_form, tokens_form=tokens_form),
    )


@owner_required
def theme_override_delete(request: HttpRequest) -> HttpResponse:
    """Move a file of site-theme/ to the trash, so the theme's own file is used again."""
    from . import theme as theme_files
    from . import trash

    site = load_site_config()
    if site.error:
        return redirect("wg_studio:dashboard")
    info = theme_files.theme_info(site)
    rel = (request.POST if request.method == "POST" else request.GET).get("file", "")
    if rel not in info.overrides():
        raise Http404
    file = info.site_theme_dir / rel
    if request.method != "POST":
        return confirm_page(
            request,
            heading=_("Remove this override?"),
            text=_("“%(file)s” will be moved to the trash and the theme's own file is used again at the next build.")
            % {"file": rel},
            action=reverse("wg_studio:theme_override_delete"),
            fields={"file": rel},
            button=_("Move to trash"),
            cancel=reverse("wg_studio:theme"),
        )
    try:
        item = trash.move_to_trash(site, file, kind="theme", actor=request.user.get_username())
    except trash.TrashError:
        messages.error(request, _("Only overrides inside the site folder can be removed here."))
        return redirect("wg_studio:theme")
    studio_audit(request, "studio.theme_override_trash", f"Moved theme override {item.rel} to the studio trash.",
                 {"file": item.rel, "trash_id": item.id})
    messages.success(request, _("Override moved to the trash. Build the site to apply it."))
    return redirect("wg_studio:theme")


# -- 3.8 backup ---------------------------------------------------------------


@owner_required
def backup_page(request: HttpRequest) -> HttpResponse:
    return render(request, "wg_studio/backup.html", studio_context(request))


@owner_required
@require_POST
def backup_download(request: HttpRequest) -> HttpResponse:
    import tempfile

    from django.http import FileResponse

    from . import backup

    site = load_site_config()
    if site.error:
        messages.error(request, _("The site's config.yaml could not be read. Fix it in a text editor, then reload this page."))
        return redirect("wg_studio:backup")
    handle = tempfile.TemporaryFile()  # noqa: SIM115 - FileResponse closes (and so removes) it
    manifest = backup.write_backup(site, handle)
    handle.seek(0)
    studio_audit(request, "studio.backup", "Backup downloaded from the studio.", {"site_files": manifest["site_files"]})
    response = FileResponse(handle, as_attachment=True, filename=backup.file_name(site), content_type="application/zip")
    response["Cache-Control"] = "no-store"
    return response
