"""Studio URLs, mounted at /studio/ (by the runtime or a standalone studio)."""

from django.urls import path

from . import views
from .nav import shop_enabled

app_name = "wg_studio"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login, name="login"),
    path("logout/", views.logout, name="logout"),
    path("language/", views.set_language, name="set_language"),
    path("content/", views.content_list, name="content"),
    path("content/new/", views.content_new, name="content_new"),
    path("content/edit/", views.content_edit, name="content_edit"),
]

if shop_enabled():
    # The shop sections import wg-runtime models: only when the runtime is installed.
    from . import shop_views

    urlpatterns += [
        path("products/", shop_views.product_list, name="products"),
        path("products/new/", shop_views.product_edit, name="product_new"),
        path("products/<int:pk>/", shop_views.product_edit, name="product_edit"),
        path("products/<int:product_pk>/variants/new/", shop_views.variant_new, name="variant_new"),
        path("variants/<int:pk>/", shop_views.variant_edit, name="variant_edit"),
    ]
