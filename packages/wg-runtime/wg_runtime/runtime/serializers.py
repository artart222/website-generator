from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework import serializers

from .redirects import is_allowed_redirect_url

# Monetary fields a storefront might be tempted to send. Prices, taxes and
# totals are ALWAYS computed on the server from the catalog, so a request that
# carries any of them is rejected outright instead of being silently ignored.
CLIENT_PRICING_FIELDS = frozenset(
    {
        "price",
        "unit_price",
        "amount",
        "subtotal",
        "subtotal_amount",
        "tax",
        "tax_amount",
        "shipping",
        "shipping_amount",
        "total",
        "total_amount",
        "discount",
        "discount_amount",
    }
)


def _max_line_quantity() -> int:
    return int(getattr(settings, "WG_CHECKOUT_MAX_QUANTITY", 100))


def _max_lines() -> int:
    return int(getattr(settings, "WG_CHECKOUT_MAX_LINES", 50))


class CheckoutLineInputSerializer(serializers.Serializer):
    """One cart line: WHAT to buy and HOW MANY. Never how much it costs."""

    sku = serializers.CharField(max_length=120, trim_whitespace=True)
    quantity = serializers.IntegerField(min_value=1)

    allowed_fields = frozenset({"sku", "quantity"})

    def to_internal_value(self, data):
        if isinstance(data, dict):
            forbidden = sorted(CLIENT_PRICING_FIELDS.intersection(data))
            if forbidden:
                raise serializers.ValidationError(
                    {
                        field: "Prices are computed by the server; do not send them."
                        for field in forbidden
                    }
                )
            unknown = sorted(set(data) - self.allowed_fields)
            if unknown:
                raise serializers.ValidationError(
                    {field: "Unknown field." for field in unknown}
                )
            if isinstance(data.get("quantity"), (bool, float)):
                raise serializers.ValidationError(
                    {"quantity": "A valid integer is required."}
                )
        return super().to_internal_value(data)

    def validate_quantity(self, value: int) -> int:
        limit = _max_line_quantity()
        if value > limit:
            raise serializers.ValidationError(
                f"Ensure this value is less than or equal to {limit}."
            )
        return value


def merge_cart_lines(value):
    """Check the cart size and merge duplicate SKUs (one line per SKU)."""
    if len(value) > _max_lines():
        raise serializers.ValidationError(
            f"A checkout may contain at most {_max_lines()} lines."
        )
    merged: dict[str, int] = {}
    for line in value:
        merged[line["sku"]] = merged.get(line["sku"], 0) + int(line["quantity"])
    limit = _max_line_quantity()
    for sku, quantity in merged.items():
        if quantity > limit:
            raise serializers.ValidationError(
                f"Total quantity for '{sku}' exceeds the limit of {limit}."
            )
    return [{"sku": sku, "quantity": quantity} for sku, quantity in merged.items()]


class CheckoutSessionInputSerializer(serializers.Serializer):
    provider = serializers.CharField(required=False, allow_blank=True, default="")
    metadata = serializers.DictField(child=serializers.JSONField(), required=False, default=dict)
    success_url = serializers.URLField(required=False, allow_blank=True, default="")
    failure_url = serializers.URLField(required=False, allow_blank=True, default="")
    status_url = serializers.URLField(required=False, allow_blank=True, default="")
    # A cart: one line per product/variant (duplicates are merged server-side).
    lines = CheckoutLineInputSerializer(many=True, allow_empty=False)
    # A coupon code only; the server works out the discount.
    coupon = serializers.CharField(required=False, allow_blank=True, default="", max_length=64)

    @staticmethod
    def _validate_redirect(value: str) -> str:
        if value and not is_allowed_redirect_url(value):
            raise serializers.ValidationError(
                "Host is not in WG_ALLOWED_REDIRECT_HOSTS."
            )
        return value

    def validate_success_url(self, value: str) -> str:
        return self._validate_redirect(value)

    def validate_failure_url(self, value: str) -> str:
        return self._validate_redirect(value)

    def validate_status_url(self, value: str) -> str:
        return self._validate_redirect(value)

    def validate(self, attrs):
        forbidden = sorted(CLIENT_PRICING_FIELDS.intersection(self.initial_data or {}))
        if forbidden:
            raise serializers.ValidationError(
                {
                    field: "Prices are computed by the server; do not send them."
                    for field in forbidden
                }
            )
        return attrs

    def validate_metadata(self, value):
        """``customer_email`` (optional) is where order e-mails go; it must be valid."""
        email = value.get("customer_email")
        if email not in (None, ""):
            email = str(email).strip()
            try:
                validate_email(email)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({"customer_email": "Enter a valid e-mail address."}) from exc
            value["customer_email"] = email
        return value

    def validate_lines(self, value):
        return merge_cart_lines(value)


class CheckoutSessionResponseSerializer(serializers.Serializer):
    order_id = serializers.CharField()
    status = serializers.CharField()
    redirect_url = serializers.CharField()
    payment_reference = serializers.CharField()


class OrderLineSerializer(serializers.Serializer):
    title = serializers.CharField()
    sku = serializers.CharField()
    quantity = serializers.IntegerField()
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()


class OrderStatusSerializer(serializers.Serializer):
    order_id = serializers.CharField()
    status = serializers.CharField()
    subtotal_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    discount_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    coupon_code = serializers.CharField(required=False, allow_blank=True, default="")
    tax_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    shipping_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    provider = serializers.CharField()
    lines = OrderLineSerializer(many=True)
    metadata = serializers.DictField(child=serializers.JSONField(), required=False, default=dict)
    created_at = serializers.DateTimeField(required=False)
    awaiting_seller_confirmation = serializers.BooleanField(required=False, default=False)


class ProductVariantSerializer(serializers.Serializer):
    sku = serializers.CharField()
    label = serializers.CharField()
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    metadata = serializers.DictField(child=serializers.JSONField(), required=False, default=dict)


class ProductCatalogSerializer(serializers.Serializer):
    id = serializers.CharField(required=False)
    name = serializers.CharField()
    slug = serializers.CharField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.DictField(child=serializers.JSONField(), required=False, default=dict)
    variants = ProductVariantSerializer(many=True)


class CatalogSnapshotSerializer(serializers.Serializer):
    products = ProductCatalogSerializer(many=True)


class CouponCheckInputSerializer(serializers.Serializer):
    """``{coupon, lines}``: what a cart would pay with a coupon (nothing is reserved)."""

    coupon = serializers.CharField(max_length=64)
    lines = CheckoutLineInputSerializer(many=True, allow_empty=False)

    def validate(self, attrs):
        forbidden = sorted(CLIENT_PRICING_FIELDS.intersection(self.initial_data or {}))
        if forbidden:
            raise serializers.ValidationError(
                {field: "Prices are computed by the server; do not send them." for field in forbidden}
            )
        return attrs

    def validate_lines(self, value):
        return merge_cart_lines(value)
