"""Image uploads in the studio (Phase 3.3): the media page, page images and product images."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from core.content_files import FrontMatterError
from django.contrib import messages
from django.http import FileResponse, Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from wg_contracts.l10n import localize_digits

from . import content, media
from .auth import content_required
from .forms import ImageUploadForm
from .money import panel_locale
from .sitefiles import SiteInfo, load_site_config
from .views import studio_audit, studio_context

PRODUCT_MODELS = {"product"}


def limit_text() -> str:
    """The upload limit in megabytes, with the owner's digits."""
    megabytes = media.max_bytes() / (1024 * 1024)
    value = int(megabytes) if megabytes == int(megabytes) else round(megabytes, 1)
    return str(localize_digits(value, panel_locale().digits))


def refusal(error: media.MediaError) -> str:
    """Why an upload was refused, in the owner's language."""
    if error.code == "size":
        return str(_("The image is too large. The limit is %(size)s MB.") % {"size": limit_text()})
    if error.code == "empty":
        return str(_("The file is empty."))
    if error.code == "mismatch":
        return str(_("The file name does not match the image type. Check the file and try again."))
    if error.code == "storage":
        return str(_("The site has no assets folder inside it (build.asset_dirs), so images cannot be stored."))
    return str(_("This is not an accepted image. Upload a JPEG, PNG, GIF, WebP or AVIF file."))


def store_upload(request: HttpRequest, site: SiteInfo, form: ImageUploadForm) -> media.StoredImage | None:
    """Store the form's image, or add the reason to the form and return None."""
    try:
        stored = media.store(site, form.cleaned_data["image"])
    except media.MediaError as exc:
        form.add_error("image", refusal(exc))
        return None
    studio_audit(request, "studio.media_upload", f"Uploaded {stored.name}", {"file": stored.name, "url": stored.url})
    return stored


def is_product(collection: content.Collection, meta: dict[str, Any]) -> bool:
    model = str(meta.get("model") or collection.config.get("model") or "")
    return model in PRODUCT_MODELS or (not model and collection.type in {"shop", "product"})


@content_required
def media_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    form = ImageUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        stored = store_upload(request, site, form)
        if stored is not None:
            messages.success(request, _("Image uploaded. Use its address in a page or a product."))
            return redirect("wg_studio:media")
    try:
        folder = str(media.upload_dir(site)[0].relative_to(site.root.resolve()))
    except (media.MediaError, ValueError):
        folder = ""
    return render(
        request,
        "wg_studio/media.html",
        studio_context(request, site=site, form=form, images=media.uploads(site), folder=folder,
                       limit=limit_text()),
    )


@content_required
def media_file(request: HttpRequest, name: str) -> HttpResponse:
    """An uploaded image for the studio's thumbnails (the site serves its own copy)."""
    try:
        path = media.find(load_site_config(), name)
    except media.MediaError:
        path = None
    if path is None:
        raise Http404
    response = FileResponse(path.open("rb"), content_type=media.content_type(path))
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'"
    return response


@content_required
@require_POST
def content_image(request: HttpRequest) -> HttpResponse:
    """Add an image to a page or post: product pages list it in ``images``, others get it in the text."""
    site = load_site_config()
    rel = request.GET.get("file", "")
    try:
        collection, file = content.resolve(site, rel)
        meta, body, _digest = content.read(file)
    except (content.ContentError, OSError, UnicodeDecodeError, FrontMatterError):
        raise Http404 from None
    back = f"{reverse('wg_studio:content_edit')}?{urlencode({'file': rel})}"
    form = ImageUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect(back)
    stored = store_upload(request, site, form)
    if stored is None:
        for error in form.errors.get("image", []):
            messages.error(request, error)
        return redirect(back)
    product = is_product(collection, meta)
    new_meta, new_body = media.add_to_entry(
        meta, body, url=stored.url, alt=form.cleaned_data["alt"], product=product
    )
    try:
        content.save(file, new_meta, new_body, form.cleaned_data["fingerprint"])
    except content.ContentError:
        messages.error(
            request,
            _("The image was uploaded (%(url)s), but this file was changed somewhere else. Reload and add it again.")
            % {"url": stored.url},
        )
        return redirect(back)
    if product:
        messages.success(request, _("Image added to the product's pictures. Build the site to see it."))
    else:
        messages.success(request, _("Image added at the end of the text. Build the site to see it."))
    return redirect(back)
