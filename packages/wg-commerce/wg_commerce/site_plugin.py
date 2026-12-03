"""Build-time side of ``wg-commerce``: the plugin the extension registers.

This module imports ``wg-core`` and is only loaded by a site build (through
:meth:`wg_commerce.extension.CommerceExtension.register_plugins`). The
runtime adapters in :mod:`wg_commerce.extension` do not need it.
"""

from __future__ import annotations

from typing import Any

from plugins.base_plugin import BasePlugin

from .presentation import product_context


class CommercePlugin(BasePlugin):
    """Adds the product price, currency and stock keys to template contexts."""

    def modify_template_context(
        self, page: Any = None, context: dict | None = None, **kwargs: Any
    ) -> dict[str, Any] | None:
        if page is None:
            return None
        model_data = getattr(page, "model_data", None) or {}
        metadata = getattr(page, "metadata", None) or {}
        return product_context(model_data, metadata)
