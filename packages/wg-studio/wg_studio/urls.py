"""Studio URLs, mounted at /studio/ (by the runtime or a standalone studio)."""

from django.urls import path

from . import media_views, run_views, users_views, views
from .nav import shop_enabled

app_name = "wg_studio"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login, name="login"),
    path("setup/", views.first_run, name="setup"),
    path("logout/", views.logout, name="logout"),
    path("language/", views.set_language, name="set_language"),
    path("content/", views.content_list, name="content"),
    path("content/new/", views.content_new, name="content_new"),
    path("content/edit/", views.content_edit, name="content_edit"),
    path("content/delete/", views.content_delete, name="content_delete"),
    path("content/image/", media_views.content_image, name="content_image"),
    path("media/", media_views.media_list, name="media"),
    path("media/file/<str:name>", media_views.media_file, name="media_file"),
    path("theme/", views.theme_settings, name="theme"),
    path("theme/override/delete/", views.theme_override_delete, name="theme_override_delete"),
    path("trash/", views.trash_list, name="trash"),
    path("trash/<str:item_id>/restore/", views.trash_restore, name="trash_restore"),
    path("trash/<str:item_id>/purge/", views.trash_purge, name="trash_purge"),
    path("build/", run_views.build_page, name="build"),
    path("build/start/", run_views.build_start, name="build_start"),
    path("publish/start/", run_views.publish_start, name="publish_start"),
    path("runs/<int:pk>/", run_views.run_detail, name="run"),
    path("users/", users_views.user_list, name="users"),
    path("users/invite/", users_views.invite_create, name="invite_create"),
    path("users/invites/<int:pk>/revoke/", users_views.invite_revoke, name="invite_revoke"),
    path("users/<int:pk>/role/", users_views.user_role, name="user_role"),
    path("users/<int:pk>/active/", users_views.user_active, name="user_active"),
    path("invite/<str:token>/", users_views.invite_accept, name="invite_accept"),
    path("activity/", users_views.activity, name="activity"),
    path("backup/", views.backup_page, name="backup"),
    path("backup/download/", views.backup_download, name="backup_download"),
]

if shop_enabled():
    # The shop sections import wg-runtime models: only when the runtime is installed.
    from . import coupon_views, order_views, shop_views

    urlpatterns += [
        path("products/", shop_views.product_list, name="products"),
        path("products/new/", shop_views.product_edit, name="product_new"),
        path("products/<int:pk>/", shop_views.product_edit, name="product_edit"),
        path("products/<int:pk>/images/add/", shop_views.product_image_add, name="product_image_add"),
        path("products/<int:pk>/images/remove/", shop_views.product_image_remove, name="product_image_remove"),
        path("products/<int:pk>/delete/", shop_views.product_delete, name="product_delete"),
        path("products/<int:pk>/unarchive/", shop_views.product_unarchive, name="product_unarchive"),
        path("products/<int:product_pk>/variants/new/", shop_views.variant_new, name="variant_new"),
        path("variants/<int:pk>/", shop_views.variant_edit, name="variant_edit"),
        path("variants/<int:pk>/delete/", shop_views.variant_delete, name="variant_delete"),
        path("variants/<int:pk>/unarchive/", shop_views.variant_unarchive, name="variant_unarchive"),
        path("payments/", shop_views.payment_settings, name="payments"),
        path("coupons/", coupon_views.coupon_list, name="coupons"),
        path("coupons/new/", coupon_views.coupon_edit, name="coupon_new"),
        path("coupons/<int:pk>/", coupon_views.coupon_edit, name="coupon_edit"),
        path("coupons/<int:pk>/toggle/", coupon_views.coupon_toggle, name="coupon_toggle"),
        path("orders/", order_views.order_list, name="orders"),
        path("orders/<str:order_id>/", order_views.order_detail, name="order_detail"),
        path("orders/<str:order_id>/action/", order_views.order_action, name="order_action"),
    ]
