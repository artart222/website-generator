"""Products, variants and stock (Phase 3.3). Loaded only when wg-runtime is installed.

The rules follow the runtime's Django admin: every create/update is
audited, and every stock change records an InventoryAdjustment. Reserved
stock can be corrected, but not below what open orders need without an
explicit confirmation (see :func:`wg_runtime.runtime.inventory.set_stock`).
Deleting asks first;
a product or variant that an order uses is archived instead of deleted
(see :mod:`wg_runtime.runtime.catalog_removal`).
"""

from __future__ import annotations

from django.contrib import messages
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from wg_contracts.l10n import format_number
from wg_runtime.runtime import catalog_removal
from wg_runtime.runtime.audit import get_actor_label, log_model_audit_event
from wg_runtime.runtime.inventory import (
    BelowOpenOrdersError,
    StockChangedError,
    open_order_demand,
    record_inventory_change,
    set_stock,
)
from wg_runtime.runtime.models import InventoryItem, Product, ProductVariant

from .audit import record
from .auth import owner_required
from .forms import ImageUploadForm
from .media_views import limit_text, store_upload
from .money import default_currency, money, panel_locale
from .shop_forms import (
    ManualPaymentForm,
    NewVariantForm,
    ProductForm,
    StockForm,
    VariantForm,
)
from .sitefiles import load_site_config
from .views import confirm_page, studio_audit, studio_context


def _audit(request: HttpRequest, instance: object, created: bool) -> None:
    name = instance.__class__.__name__
    log_model_audit_event(
        action="studio.create" if created else "studio.update",
        user=request.user,
        instance=instance,
        description=f"{name} {'created' if created else 'updated'} in the studio.",
        metadata={"source": "studio"},
    )
    record(
        request, "studio.create" if created else "studio.update",
        f"{name} {getattr(instance, 'pk', '')} {'created' if created else 'updated'} in the studio.",
        {"model": name, "object_id": str(getattr(instance, "pk", ""))}, runtime=False,
    )


@owner_required
def product_list(request: HttpRequest) -> HttpResponse:
    site = load_site_config()
    show_archived = request.GET.get("archived") == "1"
    rows = []
    archived_count = 0
    for product in Product.objects.order_by("name").prefetch_related("variants__inventory"):
        if catalog_removal.is_archived(product):
            archived_count += 1
            if not show_archived:
                continue
        elif show_archived:
            continue
        variants = list(product.variants.all())
        stock = sum(getattr(getattr(v, "inventory", None), "available_quantity", 0) or 0 for v in variants)
        prices = [money(v.price, v.currency, site) for v in variants[:1]]
        rows.append({
            "product": product, "variants": len(variants), "stock": stock, "price": prices[0] if prices else "",
            "archived": catalog_removal.is_archived(product),
        })
    return render(
        request,
        "wg_studio/products.html",
        studio_context(request, site=site, rows=rows, show_archived=show_archived, archived_count=archived_count),
    )


@owner_required
def product_edit(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    site = load_site_config()
    product = get_object_or_404(Product, pk=pk) if pk else None
    form = ProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        _audit(request, saved, created=product is None)
        messages.success(request, _("Product saved."))
        return redirect("wg_studio:product_edit", pk=saved.pk)
    variants = []
    if product is not None:
        for variant in product.variants.order_by("id"):
            inventory = InventoryItem.objects.filter(variant=variant).first()
            variants.append({
                "variant": variant, "price": money(variant.price, variant.currency, site), "inventory": inventory,
                "archived": catalog_removal.is_archived(variant),
            })
    return render(
        request,
        "wg_studio/product_edit.html",
        studio_context(
            request, site=site, form=form, product=product, variants=variants,
            archived=product is not None and catalog_removal.is_archived(product),
            images=product_images(product) if product is not None else [],
            image_form=ImageUploadForm() if product is not None else None, limit=limit_text(),
        ),
    )


def product_images(product: Product) -> list[str]:
    """The product's picture addresses (``metadata["images"]``, the first is the main one)."""
    images = (product.metadata or {}).get("images") if isinstance(product.metadata, dict) else None
    return [str(item) for item in images] if isinstance(images, list) else []


@owner_required
@require_POST
def product_image_add(request: HttpRequest, pk: int) -> HttpResponse:
    """Upload an image into the site's assets and add it to the product's pictures."""
    product = get_object_or_404(Product, pk=pk)
    form = ImageUploadForm(request.POST, request.FILES)
    stored = store_upload(request, load_site_config(), form) if form.is_valid() else None
    if stored is None:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("wg_studio:product_edit", pk=product.pk)
    with transaction.atomic():
        locked = Product.objects.select_for_update().get(pk=product.pk)
        metadata = dict(locked.metadata) if isinstance(locked.metadata, dict) else {}
        images = product_images(locked)
        if stored.url not in images:
            images.append(stored.url)
        metadata["images"] = images
        locked.metadata = metadata
        locked.save(update_fields=["metadata", "updated_at"])
        _audit(request, locked, created=False)
    messages.success(request, _("Image added to the product's pictures. Build the site to see it."))
    return redirect("wg_studio:product_edit", pk=product.pk)


@owner_required
@require_POST
def product_image_remove(request: HttpRequest, pk: int) -> HttpResponse:
    """Take a picture off the product (the file stays in the site's assets)."""
    url = str(request.POST.get("url", ""))
    with transaction.atomic():
        product = get_object_or_404(Product.objects.select_for_update(), pk=pk)
        images = product_images(product)
        if url in images:
            images.remove(url)
            metadata = dict(product.metadata) if isinstance(product.metadata, dict) else {}
            metadata["images"] = images
            product.metadata = metadata
            product.save(update_fields=["metadata", "updated_at"])
            _audit(request, product, created=False)
            messages.success(request, _("Image removed from the product. The file stays in the media library."))
    return redirect("wg_studio:product_edit", pk=pk)


@owner_required
def variant_new(request: HttpRequest, product_pk: int) -> HttpResponse:
    site = load_site_config()
    product = get_object_or_404(Product, pk=product_pk)
    form = NewVariantForm(request.POST or None, initial={"currency": default_currency(site)})
    if request.method == "POST" and form.is_valid():
        actor = get_actor_label(request.user)
        with transaction.atomic():
            variant = form.save(commit=False)
            variant.product = product
            variant.save()
            item = InventoryItem.objects.create(variant=variant, sku=variant.sku, available_quantity=0)
            item.available_quantity = form.cleaned_data["initial_stock"]
            item.save(update_fields=["available_quantity", "updated_at"])
            record_inventory_change(
                item, old_available=0, old_reserved=0, actor=actor, reason="initial stock",
                source="studio", action="studio.inventory_adjust",
            )
            _audit(request, variant, created=True)
        messages.success(request, _("Variant added."))
        return redirect("wg_studio:product_edit", pk=product.pk)
    return render(
        request, "wg_studio/variant_edit.html", studio_context(request, site=site, form=form, product=product)
    )


@owner_required
def variant_edit(request: HttpRequest, pk: int) -> HttpResponse:
    site = load_site_config()
    variant = get_object_or_404(ProductVariant.objects.select_related("product"), pk=pk)
    item, _created = InventoryItem.objects.get_or_create(variant=variant, defaults={"sku": variant.sku})
    form = VariantForm(request.POST or None, instance=variant, prefix="variant")
    stock = StockForm(
        request.POST if request.POST.get("action") == "stock" else None, prefix="stock",
        initial={
            "available": item.available_quantity, "expected": item.available_quantity,
            "reserved": item.reserved_quantity, "expected_reserved": item.reserved_quantity,
        },
    )
    if request.method == "POST":
        if request.POST.get("action") == "stock":
            if stock.is_valid():
                data = stock.cleaned_data
                try:
                    set_stock(
                        item.pk,
                        available=data["available"],
                        reserved=data.get("reserved"),
                        expected_available=data.get("expected"),
                        expected_reserved=data.get("expected_reserved"),
                        allow_below_open_orders=bool(data.get("confirm_below_orders")),
                        actor=get_actor_label(request.user),
                        reason=data.get("reason", ""),
                    )
                except StockChangedError:
                    messages.error(request, _("The stock changed (probably an order) since you opened this page. Check the new number and try again."))
                except BelowOpenOrdersError as exc:
                    stock.add_error(
                        "reserved",
                        _("Open orders need %(needed)s. Tick the box below to save a lower number anyway.")
                        % {"needed": format_number(exc.needed, panel_locale(site))},
                    )
                else:
                    messages.success(request, _("Stock saved."))
                    return redirect("wg_studio:variant_edit", pk=variant.pk)
                if not stock.errors:
                    return redirect("wg_studio:variant_edit", pk=variant.pk)
        elif form.is_valid():
            saved = form.save()
            if item.sku != saved.sku:
                item.sku = saved.sku
                item.save(update_fields=["sku", "updated_at"])
            _audit(request, saved, created=False)
            messages.success(request, _("Variant saved."))
            return redirect("wg_studio:variant_edit", pk=variant.pk)
    history = item.adjustments.order_by("-created_at")[:20]
    return render(
        request,
        "wg_studio/variant_edit.html",
        studio_context(
            request, site=site, form=form, stock=stock, product=variant.product, variant=variant, item=item,
            history=history, price=money(variant.price, variant.currency, site),
            archived=catalog_removal.is_archived(variant), needed=open_order_demand(variant.pk),
        ),
    )


def _usage_notes(counts: dict[str, int]) -> list[str]:
    notes = []
    if counts["order_lines"]:
        notes.append(_("Order lines that use it: %(count)s") % {"count": counts["order_lines"]})
    if counts["reserved"]:
        notes.append(_("Units reserved for open orders: %(count)s") % {"count": counts["reserved"]})
    return notes


@owner_required
def product_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete a product, or archive it when an order uses it (GET asks, POST acts)."""
    product = get_object_or_404(Product, pk=pk)
    if request.method != "POST":
        ids = list(product.variants.values_list("pk", flat=True))
        counts = catalog_removal.usage(ids)
        used = bool(counts["order_lines"] or counts["reserved"])
        return confirm_page(
            request,
            heading=_("Archive this product?") if used else _("Delete this product?"),
            text=(
                _("Orders use “%(name)s”, so it is archived instead of deleted: it is hidden from the shop and cannot be bought, and its orders keep their items.")
                if used else
                _("“%(name)s”, its variants and their stock history will be deleted. No order uses it.")
            ) % {"name": product.name},
            notes=_usage_notes(counts),
            action=reverse("wg_studio:product_delete", args=[product.pk]),
            fields={},
            button=_("Archive") if used else _("Delete"),
            cancel=reverse("wg_studio:product_edit", args=[product.pk]),
        )
    outcome = catalog_removal.remove_product(product.pk, actor=get_actor_label(request.user))
    if outcome == "archived":
        messages.success(request, _("Product archived. Build the site to remove it from the shop pages."))
        return redirect("wg_studio:product_edit", pk=pk)
    messages.success(request, _("Product deleted. Build the site to remove it from the shop pages."))
    return redirect("wg_studio:products")


@owner_required
def variant_delete(request: HttpRequest, pk: int) -> HttpResponse:
    """Delete a variant, or archive it when an order uses it (GET asks, POST acts)."""
    variant = get_object_or_404(ProductVariant.objects.select_related("product"), pk=pk)
    product_pk = variant.product.pk
    if request.method != "POST":
        counts = catalog_removal.usage([variant.pk])
        used = bool(counts["order_lines"] or counts["reserved"])
        return confirm_page(
            request,
            heading=_("Archive this variant?") if used else _("Delete this variant?"),
            text=(
                _("Orders use “%(name)s”, so it is archived instead of deleted: it cannot be bought any more, and its orders keep their items.")
                if used else
                _("“%(name)s” and its stock history will be deleted. No order uses it.")
            ) % {"name": f"{variant.label} ({variant.sku})"},
            notes=_usage_notes(counts),
            action=reverse("wg_studio:variant_delete", args=[variant.pk]),
            fields={},
            button=_("Archive") if used else _("Delete"),
            cancel=reverse("wg_studio:variant_edit", args=[variant.pk]),
        )
    outcome = catalog_removal.remove_variant(variant.pk, actor=get_actor_label(request.user))
    if outcome == "archived":
        messages.success(request, _("Variant archived. Build the site to update the shop pages."))
    else:
        messages.success(request, _("Variant deleted. Build the site to update the shop pages."))
    return redirect("wg_studio:product_edit", pk=product_pk)


@owner_required
@require_POST
def product_unarchive(request: HttpRequest, pk: int) -> HttpResponse:
    product = get_object_or_404(Product, pk=pk)
    catalog_removal.unarchive(product, actor=get_actor_label(request.user))
    messages.success(request, _("Taken out of the archive. It stays hidden until you publish it."))
    return redirect("wg_studio:product_edit", pk=pk)


@owner_required
@require_POST
def variant_unarchive(request: HttpRequest, pk: int) -> HttpResponse:
    variant = get_object_or_404(ProductVariant, pk=pk)
    catalog_removal.unarchive(variant, actor=get_actor_label(request.user))
    messages.success(request, _("Taken out of the archive. It stays hidden until you publish it."))
    return redirect("wg_studio:variant_edit", pk=pk)


@owner_required
def payment_settings(request: HttpRequest) -> HttpResponse:
    """Card-to-card details (``integrations.payments`` in config.yaml).

    The runtime notices the edited file and uses the new details for the
    next order; existing orders keep the details they were given.
    """
    from . import payments
    from .yamledit import YamlEditError

    site = load_site_config()
    if site.error:
        return redirect("wg_studio:dashboard")
    name, current, is_default = payments.manual_provider(site)
    form = ManualPaymentForm(
        request.POST or None,
        initial={**{key: current.get(key, "") for key in payments.FIELDS}, "make_default": is_default or not current},
    )
    if request.method == "POST" and form.is_valid():
        try:
            saved = payments.save_manual_provider(
                site, form.cleaned_data, make_default=bool(form.cleaned_data.get("make_default"))
            )
        except YamlEditError:
            messages.error(request, _("The YAML file could not be read for editing. Fix it in a text editor; nothing was saved."))
        else:
            studio_audit(
                request, "studio.payment_settings", f"Card-to-card details of '{saved}' changed in the studio.",
                {"provider": saved, "default": bool(form.cleaned_data.get("make_default"))},
            )
            messages.success(request, _("Card-to-card details saved. New orders show them right away."))
            return redirect("wg_studio:payments")
    return render(
        request,
        "wg_studio/payments.html",
        studio_context(request, site=site, form=form, provider=name, is_default=is_default, configured=bool(current)),
    )
