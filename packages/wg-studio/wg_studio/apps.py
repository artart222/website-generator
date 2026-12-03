from __future__ import annotations

from django.apps import AppConfig


class StudioConfig(AppConfig):
    name = "wg_studio"
    label = "wg_studio"
    verbose_name = "Studio"
    default_auto_field = "django.db.models.BigAutoField"
