"""The studio's sections. Shop sections appear only with wg-runtime installed;
each user sees only the sections their role may open."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.apps import apps
from django.utils.translation import gettext_lazy as _

from .auth import CAP_CONTENT, CAP_ORDERS, CAP_OWNER, can

RUNTIME_APP = "wg_runtime.runtime"


def shop_enabled() -> bool:
    """True when the order runtime (and so wg-commerce) is installed in this Django project."""
    return bool(apps.is_installed(RUNTIME_APP))


@dataclass(frozen=True)
class Section:
    url_name: str
    label: object
    shop: bool = False
    capability: str = ""  # empty: every studio user


SECTIONS = [
    Section("wg_studio:dashboard", _("Dashboard")),
    Section("wg_studio:content", _("Pages and posts"), capability=CAP_CONTENT),
    Section("wg_studio:media", _("Images"), capability=CAP_CONTENT),
    Section("wg_studio:theme", _("Site and theme"), capability=CAP_OWNER),
    Section("wg_studio:build", _("Build and publish"), capability=CAP_CONTENT),
    Section("wg_studio:products", _("Products"), shop=True, capability=CAP_OWNER),
    Section("wg_studio:orders", _("Orders"), shop=True, capability=CAP_ORDERS),
    Section("wg_studio:coupons", _("Coupons"), shop=True, capability=CAP_OWNER),
    Section("wg_studio:payments", _("Card-to-card"), shop=True, capability=CAP_OWNER),
    Section("wg_studio:trash", _("Trash"), capability=CAP_CONTENT),
    Section("wg_studio:users", _("Users"), capability=CAP_OWNER),
    Section("wg_studio:activity", _("Activity"), capability=CAP_OWNER),
    Section("wg_studio:backup", _("Backup"), capability=CAP_OWNER),
]


def sections(user: Any = None) -> list[Section]:
    """The sections ``user`` may open (all of them when ``user`` is None)."""
    return [
        section
        for section in SECTIONS
        if (not section.shop or shop_enabled())
        and (user is None or not section.capability or can(user, section.capability))
    ]
