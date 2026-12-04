"""The studio's sections. Shop sections appear only with wg-runtime installed."""

from __future__ import annotations

from dataclasses import dataclass

from django.apps import apps
from django.utils.translation import gettext_lazy as _

RUNTIME_APP = "wg_runtime.runtime"


def shop_enabled() -> bool:
    """True when the order runtime (and so wg-commerce) is installed in this Django project."""
    return bool(apps.is_installed(RUNTIME_APP))


@dataclass(frozen=True)
class Section:
    url_name: str
    label: object
    shop: bool = False


SECTIONS = [
    Section("wg_studio:dashboard", _("Dashboard")),
    Section("wg_studio:content", _("Pages and posts")),
    Section("wg_studio:media", _("Images")),
    Section("wg_studio:theme", _("Site and theme")),
    Section("wg_studio:build", _("Build and publish")),
    Section("wg_studio:products", _("Products"), shop=True),
    Section("wg_studio:orders", _("Orders"), shop=True),
    Section("wg_studio:coupons", _("Coupons"), shop=True),
    Section("wg_studio:payments", _("Card-to-card"), shop=True),
    Section("wg_studio:trash", _("Trash")),
    Section("wg_studio:backup", _("Backup")),
]


def sections() -> list[Section]:
    return [section for section in SECTIONS if not section.shop or shop_enabled()]
