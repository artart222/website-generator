import hashlib
import hmac

from django.conf import settings
from django.db.models import Prefetch
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .auth import PUBLIC_STOREFRONT, IsStaffUser
from .coupons import CouponError, check_coupon
from .integrations import (  # pylint: disable=no-name-in-module
    IntegrationResolutionError,
    InvalidTransitionError,
    OutOfStockCheckoutError,
    adapter_verifies_with_provider,
    apply_payment_callback,
    cancel_unpaid_order,
    confirm_manual_payment,
    create_checkout_order,
    resolve_payment_adapter,
)
from .models import Order, Product, ProductVariant
from .redirects import is_allowed_redirect_url, with_query
from .serializers import (
    CatalogSnapshotSerializer,
    CheckoutSessionInputSerializer,
    CouponCheckInputSerializer,
    OrderStatusSerializer,
)


def _request_base_url(request: Request) -> str:
    return request.build_absolute_uri("/").rstrip("/")  # type: ignore[no-any-return]  # untyped Django ORM


class ThrottledTokenObtainPairView(TokenObtainPairView):
    """JWT login, rate-limited per client IP to slow down password guessing."""

    throttle_scope = "login"


class ThrottledTokenRefreshView(TokenRefreshView):
    throttle_scope = "login"


def _callback_signature_is_valid(order_id: str, status: str, reference: str, signature: str) -> bool:
    """Verify an HMAC-SHA256 signature over ``order_id:status:reference``.

    The shared secret is ``WG_PAYMENT_CALLBACK_SECRET``. Without a valid
    signature a callback can never change an order's state.
    """
    secret = getattr(settings, "WG_PAYMENT_CALLBACK_SECRET", "")
    if not secret:
        return False
    message = f"{order_id}:{status}:{reference}".encode()
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(signature or ""))


def _callback_is_trusted(
    *, order: Order, status: str, reference: str, signature: str
) -> bool:
    """May this callback change the order's state?

    Yes when it carries a valid HMAC signature, or when the order's payment
    adapter verifies the payment server-to-server with the provider. Signing
    can only be switched off (``WG_REQUIRE_SIGNED_CALLBACKS=False``) in DEBUG.
    """
    if not getattr(settings, "WG_REQUIRE_SIGNED_CALLBACKS", True):
        return True
    if _callback_signature_is_valid(order.order_id, status, reference, signature):
        return True
    adapter, _ = resolve_payment_adapter(order)
    return bool(adapter_verifies_with_provider(adapter))


@method_decorator(csrf_exempt, name="dispatch")
class CheckoutSessionAPIView(APIView):
    permission_classes = PUBLIC_STOREFRONT
    throttle_scope = "checkout"

    def post(self, request: Request) -> Response:
        serializer = CheckoutSessionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            order, payment_attempt, redirect_url = create_checkout_order(
                request_base_url=_request_base_url(request),
                validated_data=dict(serializer.validated_data),
            )
        except OutOfStockCheckoutError as exc:
            return Response({"detail": str(exc), "code": "out_of_stock", "available": exc.shortages}, status=409)
        except CouponError as exc:
            return _coupon_error(exc)
        except IntegrationResolutionError as exc:
            return Response({"detail": str(exc)}, status=400)

        return Response(
            {
                "order_id": order.order_id,
                "status": "pending"
                if order.status == Order.STATUS_PENDING_PAYMENT
                else order.status,
                "redirect_url": redirect_url,
                "payment_reference": payment_attempt.attempt_id,
            }
        )


def _coupon_error(exc: CouponError) -> Response:
    return Response(
        {"detail": str(exc), "code": "invalid_coupon", "reason": exc.reason, **exc.details},
        status=400,
    )


@method_decorator(csrf_exempt, name="dispatch")
class CouponCheckAPIView(APIView):
    """What a cart would pay with a coupon. Nothing is reserved or counted.

    Same throttle as checkout, so codes cannot be guessed quickly.
    """

    permission_classes = PUBLIC_STOREFRONT
    throttle_scope = "checkout"

    def post(self, request: Request) -> Response:
        from .integrations.services import checkout_subtotal, resolve_checkout_lines

        serializer = CouponCheckInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            lines = resolve_checkout_lines(list(serializer.validated_data["lines"]))
        except IntegrationResolutionError as exc:
            return Response({"detail": str(exc)}, status=400)
        currency = str(lines[0]["currency"])
        subtotal = checkout_subtotal(lines)
        try:
            applied = check_coupon(
                serializer.validated_data["coupon"], subtotal=subtotal, currency=currency
            )
        except CouponError as exc:
            return _coupon_error(exc)
        return Response(
            {
                "coupon": applied.code,
                "currency": currency,
                "subtotal_amount": str(subtotal),
                "discount_amount": str(applied.discount),
                "subtotal_after_discount": str(subtotal - applied.discount),
            }
        )


@method_decorator(csrf_exempt, name="dispatch")
class PaymentCallbackAPIView(APIView):
    """Payment provider callbacks.

    * ``POST`` is the server-to-server webhook. It must be signed (HMAC) unless
      the adapter verifies with the provider itself; otherwise 400. A result
      that does not fit the order's state (e.g. ``paid -> failed``) is 409.
    * ``GET`` is the shopper's browser returning from the gateway. It only
      changes state when the request is trusted the same way; an unsigned GET
      never marks an order paid - it just redirects based on the order's
      current, server-side status.
    """

    permission_classes = PUBLIC_STOREFRONT
    throttle_scope = "payment_callback"

    def get(self, request: Request) -> HttpResponseRedirect:
        order_id = str(request.query_params.get("order_id", ""))
        status = str(request.query_params.get("status", "")).strip()
        reference = str(request.query_params.get("reference", "")).strip()
        idempotency_key = str(request.query_params.get("idempotency_key", ""))
        signature = str(request.query_params.get("signature", ""))
        order = get_object_or_404(Order, order_id=order_id)

        trusted = bool(status) and _callback_is_trusted(
            order=order, status=status, reference=reference, signature=signature
        )
        if trusted:
            try:
                order, _, _ = apply_payment_callback(
                    order=order,
                    requested_status=status,
                    reference=reference,
                    idempotency_key=idempotency_key,
                )
            except InvalidTransitionError:
                order.refresh_from_db()
                return _browser_redirect(order, error="invalid_transition")
            except IntegrationResolutionError:
                return _browser_redirect(order, error="verification_failed")

        return _browser_redirect(order)

    def post(self, request: Request) -> Response:
        order_id = str(request.data.get("order_id", ""))
        status = str(request.data.get("status", "")).strip()
        reference = str(request.data.get("reference", "")).strip()
        signature = (
            str(request.data.get("signature", "")).strip()
            or str(request.headers.get("X-Signature", "")).strip()
        )
        idempotency_key = (
            str(request.data.get("idempotency_key", "")).strip()
            or str(request.headers.get("Idempotency-Key", "")).strip()
        )
        order = get_object_or_404(Order, order_id=order_id)
        if not status:
            return Response({"detail": "Missing payment status."}, status=400)
        if not _callback_is_trusted(
            order=order, status=status, reference=reference, signature=signature
        ):
            return Response(
                {"detail": "Invalid or missing payment callback signature."}, status=400
            )
        try:
            order, _, _ = apply_payment_callback(
                order=order,
                requested_status=status,
                reference=reference,
                idempotency_key=idempotency_key,
            )
        except InvalidTransitionError as exc:
            return Response(
                {"detail": str(exc), "order_id": order.order_id, "status": order.status},
                status=409,
            )
        except IntegrationResolutionError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({"order_id": order.order_id, "status": order.status})


def _browser_redirect(order: Order, *, error: str = "") -> HttpResponseRedirect:
    """Send the shopper back to the storefront based on server-side status.

    The destination is re-checked against ``WG_ALLOWED_REDIRECT_HOSTS`` (the
    allow-list may have changed since checkout); anything else falls back to
    the runtime's own order-status endpoint. Query values are URL-encoded.
    """
    if error:
        destination = order.failure_url
        status = "error"
    elif order.status == Order.STATUS_PAID:
        destination = order.success_url
        status = order.status
    elif order.status == Order.STATUS_PENDING_PAYMENT:
        destination = order.status_url or order.failure_url
        status = order.status
    else:
        destination = order.failure_url
        status = order.status
    if not is_allowed_redirect_url(destination):
        destination = reverse("public-order-status", kwargs={"order_id": order.order_id})
    return HttpResponseRedirect(
        with_query(destination, {"order_id": order.order_id, "status": status, "error": error})
    )


PUBLIC_ORDER_METADATA_KEYS = ("payment_method", "payment_instructions")


class PublicOrderStatusAPIView(APIView):
    permission_classes = PUBLIC_STOREFRONT
    throttle_scope = "order_status"

    def get(self, request: Request, order_id: str) -> Response:
        order = get_object_or_404(Order, order_id=order_id)
        serializer = OrderStatusSerializer(
            {
                "order_id": order.order_id,
                "status": order.status,
                "subtotal_amount": order.subtotal_amount,
                "discount_amount": order.discount_amount,
                "coupon_code": order.coupon_code,
                "tax_amount": order.tax_amount,
                "shipping_amount": order.shipping_amount,
                "total_amount": order.total_amount,
                "currency": order.currency,
                "provider": order.provider,
                "lines": [
                    {
                        "title": line.title,
                        "sku": line.sku,
                        "quantity": line.quantity,
                        "price": line.price,
                        "currency": line.currency,
                    }
                    for line in order.lines.all()
                ],
                # Only what the shopper needs; customer details and internal
                # keys stay private (anyone with the order id can read this).
                "metadata": {
                    key: value
                    for key, value in (order.metadata or {}).items()
                    if key in PUBLIC_ORDER_METADATA_KEYS
                },
                "created_at": order.created_at,
                "awaiting_seller_confirmation": (
                    order.status == Order.STATUS_PENDING_PAYMENT
                    and (order.metadata or {}).get("payment_method") == "manual"
                ),
            }
        )
        return Response(serializer.data)


class CatalogSnapshotAPIView(APIView):
    permission_classes = PUBLIC_STOREFRONT

    def get(self, request: Request) -> Response:
        products = []
        published_variants = Prefetch(
            "variants",
            queryset=ProductVariant.objects.filter(is_published=True),
            to_attr="published_variants",
        )
        product_qs = Product.objects.filter(is_published=True).prefetch_related(
            published_variants
        )
        for product in product_qs:
            variants = []
            for variant in product.published_variants:
                variants.append(
                    {
                        "sku": variant.sku,
                        "label": variant.label,
                        "price": variant.price,
                        "currency": variant.currency,
                        "metadata": variant.metadata,
                    }
                )

            products.append(
                {
                    "id": str(product.id),
                    "name": product.name,
                    "slug": product.slug,
                    "description": product.description,
                    "metadata": product.metadata,
                    "variants": variants,
                }
            )

        serializer = CatalogSnapshotSerializer({"products": products})
        return Response(serializer.data)


class OrderListAPIView(APIView):
    """Staff-only order listing (requires JWT from ``/token/obtain/``)."""

    permission_classes = (IsStaffUser,)

    def get(self, request: Request) -> Response:
        orders = []
        for order in Order.objects.order_by("-created_at")[:100]:
            orders.append(
                {
                    "order_id": order.order_id,
                    "status": order.status,
                    "total_amount": str(order.total_amount),
                    "currency": order.currency,
                    "provider": order.provider,
                    "created_at": order.created_at.isoformat() if order.created_at else "",
                }
            )
        return Response({"orders": orders})


class _StaffOrderActionView(APIView):
    permission_classes = (IsStaffUser,)

    @staticmethod
    def _actor(request: Request) -> str:
        user = request.user
        return f"staff:{getattr(user, 'username', '') or getattr(user, 'pk', '')}"


class StaffConfirmManualPaymentAPIView(_StaffOrderActionView):
    """Seller confirms a card-to-card / offline payment (staff JWT)."""

    def post(self, request: Request, order_id: str) -> Response:
        order = get_object_or_404(Order, order_id=order_id)
        try:
            order, attempt = confirm_manual_payment(
                order=order,
                actor=self._actor(request),
                reference=str(request.data.get("reference", "")),
                note=str(request.data.get("note", "")),
            )
        except InvalidTransitionError as exc:
            return Response({"detail": str(exc), "status": order.status}, status=409)
        except IntegrationResolutionError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(
            {
                "order_id": order.order_id,
                "status": order.status,
                "payment_attempt_id": attempt.attempt_id,
            }
        )


class StaffCancelOrderAPIView(_StaffOrderActionView):
    """Seller cancels an unpaid order. Orders are never auto-cancelled."""

    def post(self, request: Request, order_id: str) -> Response:
        order = get_object_or_404(Order, order_id=order_id)
        try:
            order = cancel_unpaid_order(
                order=order,
                actor=self._actor(request),
                reason=str(request.data.get("reason", "")) or "cancelled_by_staff",
            )
        except InvalidTransitionError as exc:
            return Response({"detail": str(exc), "status": order.status}, status=409)
        return Response({"order_id": order.order_id, "status": order.status})
