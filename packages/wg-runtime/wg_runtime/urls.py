from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("wg_runtime.runtime.urls")),
]

if getattr(settings, "WG_STUDIO_ENABLED", False):
    urlpatterns.insert(1, path("studio/", include("wg_studio.urls")))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
