"""Template tags and filters available in every theme template.

Registered as a Django template *builtin* by :class:`DjangoTemplateEngine`, so
themes use them without ``{% load %}``.
"""

from __future__ import annotations

from typing import Any

from core.urls import absolute_url as _absolute_url
from core.urls import with_base_path
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def relative_url(context: Any, path: Any) -> str:
    """``{% relative_url "/shop/" %}`` -> ``/repo/shop/`` under ``site.base_path``."""
    return with_base_path(path, str(context.get("site_base_path", "") or ""))


@register.simple_tag(takes_context=True)
def absolute_url(context: Any, path: Any) -> str:
    """``{% absolute_url "/shop/" %}`` -> ``https://example.com/repo/shop/``."""
    rel = with_base_path(path, str(context.get("site_base_path", "") or ""))
    return _absolute_url(context.get("site_base_url", ""), rel)
