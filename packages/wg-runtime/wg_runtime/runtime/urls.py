from django.urls import path
from .views import (
    CatalogSnapshotAPIView,
    CheckoutSessionAPIView,
    OrderListAPIView,
    PaymentCallbackAPIView,
    PublicOrderStatusAPIView,
    ThrottledTokenObtainPairView,
    ThrottledTokenRefreshView,
)

urlpatterns = [
    path("token/obtain/", ThrottledTokenObtainPairView.as_view(), name="token-obtain"),
    path("token/refresh/", ThrottledTokenRefreshView.as_view(), name="token-refresh"),
    path("checkout/session", CheckoutSessionAPIView.as_view(), name="checkout-session"),
    path("catalog/snapshot", CatalogSnapshotAPIView.as_view(), name="catalog-snapshot"),
    path("payments/callback", PaymentCallbackAPIView.as_view(), name="payment-callback"),
    path("orders/<str:order_id>", PublicOrderStatusAPIView.as_view(), name="public-order-status"),
    path("staff/orders", OrderListAPIView.as_view(), name="staff-order-list"),
]
