from django.urls import path

from .views import (
    CatalogSnapshotAPIView,
    CheckoutSessionAPIView,
    CouponCheckAPIView,
    OrderListAPIView,
    PaymentCallbackAPIView,
    PublicOrderStatusAPIView,
    StaffCancelOrderAPIView,
    StaffConfirmManualPaymentAPIView,
    ThrottledTokenObtainPairView,
    ThrottledTokenRefreshView,
)

urlpatterns = [
    path("token/obtain/", ThrottledTokenObtainPairView.as_view(), name="token-obtain"),
    path("token/refresh/", ThrottledTokenRefreshView.as_view(), name="token-refresh"),
    path("checkout/session", CheckoutSessionAPIView.as_view(), name="checkout-session"),
    path("coupons/check", CouponCheckAPIView.as_view(), name="coupon-check"),
    path("catalog/snapshot", CatalogSnapshotAPIView.as_view(), name="catalog-snapshot"),
    path("payments/callback", PaymentCallbackAPIView.as_view(), name="payment-callback"),
    path("orders/<str:order_id>", PublicOrderStatusAPIView.as_view(), name="public-order-status"),
    path("staff/orders", OrderListAPIView.as_view(), name="staff-order-list"),
    path(
        "staff/orders/<str:order_id>/confirm-payment",
        StaffConfirmManualPaymentAPIView.as_view(),
        name="staff-order-confirm-payment",
    ),
    path(
        "staff/orders/<str:order_id>/cancel",
        StaffCancelOrderAPIView.as_view(),
        name="staff-order-cancel",
    ),
]
