"""URLs of a standalone studio: the panel at /studio/."""

from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="wg_studio:dashboard", permanent=False)),
    path("studio/", include("wg_studio.urls")),
]
