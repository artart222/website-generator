"""Studio URLs, mounted at /studio/ (by the runtime or a standalone studio)."""

from django.urls import path

from . import views

app_name = "wg_studio"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("login/", views.login, name="login"),
    path("logout/", views.logout, name="logout"),
    path("language/", views.set_language, name="set_language"),
]
