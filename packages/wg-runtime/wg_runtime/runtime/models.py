import uuid
from decimal import Decimal

from django.db import models
from django.utils.translation import gettext_lazy as _
from wg_contracts.django_sites import SiteScopedModel

from .media import media_upload_to, validate_image_file


class Product(SiteScopedModel):
    name = models.CharField(max_length=240)
    slug = models.SlugField()
    description = models.TextField(blank=True)
    is_published = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["site_key", "slug"], name="runtime_product_site_slug")]

    def __str__(self) -> str:
        return self.name  # type: ignore[no-any-return]  # untyped Django ORM


class ProductVariant(SiteScopedModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    sku = models.CharField(max_length=120)
    label = models.CharField(max_length=180)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=12, default="USD")
    is_published = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku"]
        constraints = [models.UniqueConstraint(fields=["site_key", "sku"], name="runtime_variant_site_sku")]

    def __str__(self) -> str:
        return f"{self.product.name} ({self.sku})"


class InventoryItem(SiteScopedModel):
    variant = models.OneToOneField(ProductVariant, on_delete=models.CASCADE, related_name="inventory")
    sku = models.CharField(max_length=120)
    available_quantity = models.IntegerField(default=0)
    reserved_quantity = models.IntegerField(default=0)
    policy = models.CharField(max_length=120, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sku"]

    def __str__(self) -> str:
        return f"Inventory {self.sku}"


class InventoryAdjustment(SiteScopedModel):
    inventory_item = models.ForeignKey(
        InventoryItem, on_delete=models.CASCADE, related_name="adjustments"
    )
    old_available_quantity = models.IntegerField(default=0)
    new_available_quantity = models.IntegerField(default=0)
    delta_available_quantity = models.IntegerField(default=0)
    old_reserved_quantity = models.IntegerField(default=0)
    new_reserved_quantity = models.IntegerField(default=0)
    delta_reserved_quantity = models.IntegerField(default=0)
    actor = models.CharField(max_length=192, blank=True)
    reason = models.CharField(max_length=280, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return (
            f"Adjustment {self.inventory_item.sku} "
            f"({self.delta_available_quantity:+d}/{self.delta_reserved_quantity:+d})"
        )


def _generate_unique_id() -> str:
    return uuid.uuid4().hex


class Order(SiteScopedModel):
    STATUS_DRAFT = "draft"
    STATUS_PENDING_PAYMENT = "pending_payment"
    STATUS_PAID = "paid"
    STATUS_FULFILLED = "fulfilled"
    STATUS_REFUNDED = "refunded"
    STATUS_PARTIALLY_REFUNDED = "partially_refunded"
    STATUS_CANCELLED = "cancelled"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_DRAFT, _("Draft")),
        (STATUS_PENDING_PAYMENT, _("Pending Payment")),
        (STATUS_PAID, _("Paid")),
        (STATUS_FAILED, _("Failed")),
        (STATUS_CANCELLED, _("Cancelled")),
        (STATUS_FULFILLED, _("Fulfilled")),
        (STATUS_REFUNDED, _("Refunded")),
        (STATUS_PARTIALLY_REFUNDED, _("Partially Refunded")),
    ]

    order_id = models.CharField(max_length=64, unique=True, default=_generate_unique_id)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    shipping_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=12, default="USD")
    provider = models.CharField(max_length=120, blank=True)
    success_url = models.URLField(blank=True)
    failure_url = models.URLField(blank=True)
    status_url = models.URLField(blank=True)
    # A coupon applied at checkout: the code and the discount the server
    # worked out (total = subtotal - discount + tax + shipping).
    coupon_code = models.CharField(max_length=40, blank=True, default="")
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.order_id  # type: ignore[no-any-return]  # untyped Django ORM


class Coupon(SiteScopedModel):
    """A discount code, checked and applied only by the server at checkout.

    ``percent`` takes ``value`` percent off the subtotal; ``fixed`` takes
    ``value`` (in ``currency``, rial for IRR) off. ``min_order_amount`` is the
    smallest subtotal it applies to, ``max_uses`` how many orders may use it
    (empty = no limit; a cancelled order gives its use back), and
    ``starts_at``/``expires_at`` the period it is valid in.
    """

    KIND_PERCENT = "percent"
    KIND_FIXED = "fixed"
    KIND_CHOICES = [(KIND_PERCENT, _("Percent off")), (KIND_FIXED, _("Amount off"))]

    code = models.CharField(max_length=40)
    kind = models.CharField(max_length=12, choices=KIND_CHOICES, default=KIND_PERCENT)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=12, default="IRR")
    min_order_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    used_count = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "code"]
        constraints = [models.UniqueConstraint(fields=["site_key", "code"], name="runtime_coupon_site_code")]

    def __str__(self) -> str:
        return self.code  # type: ignore[no-any-return]  # untyped Django ORM


class OrderLine(SiteScopedModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey(ProductVariant, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=240)
    sku = models.CharField(max_length=120)
    quantity = models.IntegerField(default=1)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=12, default="USD")
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.title} x {self.quantity}"


class PaymentAttempt(SiteScopedModel):
    STATUS_PENDING = "pending"
    STATUS_PAID = "paid"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending")),
        (STATUS_PAID, _("Paid")),
        (STATUS_FAILED, _("Failed")),
        (STATUS_CANCELLED, _("Cancelled")),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payment_attempts")
    attempt_id = models.CharField(max_length=64, default=_generate_unique_id)
    provider = models.CharField(max_length=120, blank=True)
    reference = models.CharField(max_length=128, blank=True)
    event_idempotency_key = models.CharField(max_length=160, blank=True, default="", db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    currency = models.CharField(max_length=12, default="USD")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.attempt_id} ({self.status})"


class Refund(SiteScopedModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="refunds")
    payment_attempt = models.ForeignKey(PaymentAttempt, on_delete=models.SET_NULL, null=True, blank=True)
    refund_id = models.CharField(max_length=64, default=_generate_unique_id)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=12, default="USD")
    status = models.CharField(max_length=24, default="pending")
    reason = models.CharField(max_length=240, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.refund_id  # type: ignore[no-any-return]  # untyped Django ORM


class AuditEvent(SiteScopedModel):
    timestamp = models.DateTimeField(auto_now_add=True)
    actor = models.CharField(max_length=192, blank=True)
    action = models.CharField(max_length=120)
    model_name = models.CharField(max_length=120, blank=True)
    object_id = models.CharField(max_length=128, blank=True)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self) -> str:
        return f"{self.action} @ {self.timestamp.isoformat()}"


class AdminLoginThrottle(models.Model):
    """Failed ``/admin/`` sign-ins of one IP address or one account (see ``admin_login``)."""

    SCOPE_IP = "ip"
    SCOPE_ACCOUNT = "account"
    SCOPE_CHOICES = [(SCOPE_IP, "ip"), (SCOPE_ACCOUNT, "account")]

    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES)
    key = models.CharField(max_length=191)
    failures = models.PositiveIntegerField(default=0)
    first_failure_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["scope", "key"], name="runtime_admin_login_scope_key")]

    def __str__(self) -> str:
        return f"{self.scope}:{self.key} ({self.failures})"


class MediaAsset(SiteScopedModel):
    title = models.CharField(max_length=240)
    file_name = models.CharField(max_length=240)
    file_url = models.URLField(blank=True)
    media_file = models.FileField(upload_to=media_upload_to, blank=True, validators=[validate_image_file])
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title  # type: ignore[no-any-return]  # untyped Django ORM


class IntegrationOutboxEvent(SiteScopedModel):
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_DEAD_LETTER = "dead_letter"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending")),
        (STATUS_PROCESSING, _("Processing")),
        (STATUS_SUCCEEDED, _("Succeeded")),
        (STATUS_FAILED, _("Failed")),
        (STATUS_DEAD_LETTER, _("Dead Letter")),
    ]

    event_type = models.CharField(max_length=120)
    provider_domain = models.CharField(max_length=64, blank=True)
    provider_name = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default=STATUS_PENDING)
    payload = models.JSONField(default=dict, blank=True)
    result_payload = models.JSONField(default=dict, blank=True)
    idempotency_key = models.CharField(max_length=160, blank=True, default="", db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=5)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "next_attempt_at"]),
            models.Index(fields=["provider_domain", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} ({self.status})"
