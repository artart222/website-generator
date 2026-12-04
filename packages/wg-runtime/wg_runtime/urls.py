from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from wg_runtime.runtime import admin_login

urlpatterns = [
    path("admin/login/", admin_login.login, name="admin-login"),
    path("admin/", admin.site.urls),
    path("", include("wg_runtime.runtime.urls")),
]

if getattr(settings, "WG_STUDIO_ENABLED", False):
    urlpatterns.insert(2, path("studio/", include("wg_studio.urls")))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
