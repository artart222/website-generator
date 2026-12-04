"""Product, variant and stock forms (needs wg-runtime; imported only when the shop is on)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, ClassVar

from core.l10n import make_slug
from django import forms
from django.utils.translation import gettext_lazy as _
from wg_runtime.runtime.catalog_removal import is_archived
from wg_runtime.runtime.models import Product, ProductVariant


def _refuse_publishing_archived(form: forms.ModelForm) -> bool:
    published = bool(form.cleaned_data.get("is_published"))
    if published and form.instance.pk and is_archived(form.instance):
        raise forms.ValidationError(_("Take it out of the archive first, then publish it."))
    return published


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields: ClassVar[list[str]] = ["name", "slug", "description", "is_published"]
        labels: ClassVar[dict[str, Any]] = {
            "name": _("Name"),
            "slug": _("Slug"),
            "description": _("Description"),
            "is_published": _("Published (shown in the shop)"),
        }
        help_texts: ClassVar[dict[str, Any]] = {
            "slug": _("Latin letters, digits and dashes. Leave empty to make one from the name."),
        }
        widgets: ClassVar[dict[str, Any]] = {
            "description": forms.Textarea(attrs={"rows": 5, "dir": "auto"}),
            "slug": forms.TextInput(attrs={"dir": "ltr"}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["slug"].required = False

    def clean_is_published(self) -> bool:
        return _refuse_publishing_archived(self)

    def clean_slug(self) -> str:
        slug = str(self.cleaned_data.get("slug") or "").strip()
        if slug:
            return slug
        base = make_slug(self.cleaned_data.get("name") or "", "ascii") or "product"
        others = Product.objects.exclude(pk=self.instance.pk) if self.instance.pk else Product.objects.all()
        slug, counter = base, 2
        while others.filter(slug=slug).exists():
            slug = f"{base}-{counter}"
            counter += 1
        return slug


class VariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields: ClassVar[list[str]] = ["label", "sku", "price", "currency", "is_published"]
        labels: ClassVar[dict[str, Any]] = {
            "label": _("Variant name"),
            "sku": _("SKU (stock code)"),
            "price": _("Price"),
            "currency": _("Currency"),
            "is_published": _("Published (can be bought)"),
        }
        help_texts: ClassVar[dict[str, Any]] = {
            "price": _("In the currency's unit: IRR prices are in rial."),
            "currency": _("IRR for rial, IRT for Toman, or another ISO code."),
        }
        widgets: ClassVar[dict[str, Any]] = {
            "sku": forms.TextInput(attrs={"dir": "ltr"}),
            "currency": forms.TextInput(attrs={"dir": "ltr"}),
        }

    def clean_is_published(self) -> bool:
        return _refuse_publishing_archived(self)

    def clean_price(self) -> Decimal:
        price = self.cleaned_data["price"]
        if price is None or price < 0:
            raise forms.ValidationError(_("The price cannot be negative."))
        return price  # type: ignore[no-any-return]

    def clean_currency(self) -> str:
        return str(self.cleaned_data.get("currency") or "").strip().upper()


class NewVariantForm(VariantForm):
    initial_stock = forms.IntegerField(label=_("Stock"), min_value=0, initial=0)


class StockForm(forms.Form):
    available = forms.IntegerField(label=_("Available to sell"), min_value=0)
    expected = forms.IntegerField(widget=forms.HiddenInput, required=False)
    reserved = forms.IntegerField(
        label=_("Reserved for open orders"), min_value=0, required=False,
        help_text=_("Units held back for open orders. Change it after a recount, or when you hold items for an order by hand."),
    )
    expected_reserved = forms.IntegerField(widget=forms.HiddenInput, required=False)
    confirm_below_orders = forms.BooleanField(
        label=_("Save even though open orders need more than this"), required=False,
    )
    reason = forms.CharField(
        label=_("Reason (kept in the stock history)"), required=False, max_length=280
    )


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


class ManualPaymentForm(forms.Form):
    """Card-to-card details shown to the shopper (they enter nothing)."""

    card_number = forms.CharField(
        label=_("Card number"), max_length=40,
        help_text=_("16 digits. Shown to the customer on the order status page."),
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "numeric", "autocomplete": "off"}),
    )
    account_holder = forms.CharField(label=_("Account holder"), max_length=120)
    bank_name = forms.CharField(label=_("Bank"), max_length=120, required=False)
    instructions = forms.CharField(
        label=_("Note for the customer"), max_length=500, required=False,
        widget=forms.Textarea(attrs={"rows": 3, "dir": "auto"}),
        help_text=_("For example: transfer the total and write the order number in the description."),
    )
    make_default = forms.BooleanField(
        label=_("Use card-to-card for new orders"), required=False,
    )

    def clean_card_number(self) -> str:
        digits = "".join(ch for ch in self.cleaned_data["card_number"].translate(PERSIAN_DIGITS) if ch.isdigit())
        if len(digits) != 16:
            raise forms.ValidationError(_("A card number has 16 digits."))
        return "-".join(digits[index:index + 4] for index in range(0, 16, 4))
