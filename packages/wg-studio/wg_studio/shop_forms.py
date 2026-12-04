"""Product, variant, stock and coupon forms (needs wg-runtime; imported only when the shop is on)."""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, ClassVar

from core.l10n import make_slug
from django import forms
from django.utils import translation
from django.utils.translation import gettext_lazy as _
from wg_contracts.l10n import gregorian_to_jalali, jalali_to_gregorian
from wg_runtime.runtime.catalog_removal import is_archived
from wg_runtime.runtime.coupons import CODE_PATTERN, normalize_code
from wg_runtime.runtime.models import Coupon, Product, ProductVariant

from .money import studio_zone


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


DATE_PATTERN = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")


def parse_panel_date(value: Any) -> date | None:
    """``YYYY-MM-DD`` (or with slashes), Jalali when the year is before 1700.

    Persian/Arabic digits are accepted. ``None`` for an empty value,
    ``ValueError`` for a date that does not exist.
    """
    text = str(value or "").translate(PERSIAN_DIGITS).strip()
    if not text:
        return None
    match = DATE_PATTERN.match(text)
    if not match:
        raise ValueError(text)
    year, month, day = (int(part) for part in match.groups())
    if year < 1700:
        year, month, day = jalali_to_gregorian(year, month, day)
    return date(year, month, day)


def panel_date_text(value: datetime | None, *, end: bool = False) -> str:
    """A stored boundary as the date to show in the form (Jalali in Persian).

    An expiry is stored as the start of the next day, so ``end`` shows the
    day before.
    """
    if value is None:
        return ""
    local = value.astimezone(studio_zone()) - (timedelta(days=1) if end else timedelta())
    day = local.date()
    if (translation.get_language() or "fa").startswith("fa"):
        year, month, dom = gregorian_to_jalali(day.year, day.month, day.day)
        return f"{year:04d}-{month:02d}-{dom:02d}"
    return day.isoformat()


class CouponForm(forms.ModelForm):
    """A coupon. Codes are stored upper-case; dates are whole days in the studio's time zone."""

    starts_on = forms.CharField(
        label=_("Valid from"), required=False, max_length=10,
        help_text=_("A date such as 1405-01-01 (Jalali) or 2026-03-21. Leave empty to start now."),
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "numeric", "placeholder": "1405-01-01"}),
    )
    expires_on = forms.CharField(
        label=_("Valid until (inclusive)"), required=False, max_length=10,
        help_text=_("The last day it can be used. Leave empty for no end date."),
        widget=forms.TextInput(attrs={"dir": "ltr", "inputmode": "numeric", "placeholder": "1405-12-29"}),
    )

    class Meta:
        model = Coupon
        fields: ClassVar[list[str]] = [
            "code", "kind", "value", "currency", "min_order_amount", "max_uses", "is_active", "note",
        ]
        labels: ClassVar[dict[str, Any]] = {
            "code": _("Code"),
            "kind": _("Discount type"),
            "value": _("Discount"),
            "currency": _("Currency"),
            "min_order_amount": _("Minimum order"),
            "max_uses": _("Maximum number of orders"),
            "is_active": _("Active (can be used)"),
            "note": _("Note (only you see it)"),
        }
        help_texts: ClassVar[dict[str, Any]] = {
            "code": _("Latin letters, digits, - and _; 3 to 40 characters. Customers can type it in any case."),
            "value": _("A percentage (1 to 100) or an amount in the currency's unit: IRR amounts are in rial."),
            "currency": _("The coupon only works for orders in this currency."),
            "min_order_amount": _("The smallest subtotal (before tax and shipping) it works for. 0 for no minimum."),
            "max_uses": _("Leave empty for no limit. A cancelled order gives its use back."),
        }
        widgets: ClassVar[dict[str, Any]] = {
            "code": forms.TextInput(attrs={"dir": "ltr", "autocomplete": "off"}),
            "currency": forms.TextInput(attrs={"dir": "ltr"}),
            "note": forms.TextInput(attrs={"dir": "auto"}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = [
            (Coupon.KIND_PERCENT, _("Percent off the items")),
            (Coupon.KIND_FIXED, _("Fixed amount off")),
        ]
        if self.instance.pk and not self.is_bound:
            self.initial["starts_on"] = panel_date_text(self.instance.starts_at)
            self.initial["expires_on"] = panel_date_text(self.instance.expires_at, end=True)

    def clean_code(self) -> str:
        code = normalize_code(self.cleaned_data.get("code"))
        if not CODE_PATTERN.match(code):
            raise forms.ValidationError(_("Use 3 to 40 Latin letters, digits, - or _."))
        others = Coupon.objects.exclude(pk=self.instance.pk) if self.instance.pk else Coupon.objects.all()
        if others.filter(code=code).exists():
            raise forms.ValidationError(_("Another coupon already has this code."))
        return code

    def clean_currency(self) -> str:
        return str(self.cleaned_data.get("currency") or "").strip().upper()

    def clean_min_order_amount(self) -> Decimal:
        amount = self.cleaned_data.get("min_order_amount")
        if amount is None or amount < 0:
            raise forms.ValidationError(_("The minimum cannot be negative."))
        return amount  # type: ignore[no-any-return]

    def _day(self, name: str) -> date | None:
        try:
            return parse_panel_date(self.cleaned_data.get(name))
        except ValueError:
            self.add_error(name, _("Not a date. Write it like 1405-01-01 or 2026-03-21."))
            return None

    def clean(self) -> dict[str, Any]:
        data = super().clean() or {}
        kind, value = data.get("kind"), data.get("value")
        if value is not None:
            if value <= 0:
                self.add_error("value", _("The discount must be more than zero."))
            elif kind == Coupon.KIND_PERCENT and value > 100:
                self.add_error("value", _("A percentage cannot be more than 100."))
            elif kind == Coupon.KIND_PERCENT and value != value.quantize(Decimal("0.01")):
                self.add_error("value", _("Use at most two decimal places."))
        zone = studio_zone()
        starts, ends = self._day("starts_on"), self._day("expires_on")
        self.instance.starts_at = datetime.combine(starts, time.min, zone) if starts else None
        self.instance.expires_at = (
            datetime.combine(ends + timedelta(days=1), time.min, zone) if ends else None
        )
        if starts and ends and ends < starts:
            self.add_error("expires_on", _("The last day cannot be before the first day."))
        return data
