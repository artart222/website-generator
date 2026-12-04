"""Plugin base class and lifecycle event vocabulary.

Plugins subclass :class:`BasePlugin` and override the lifecycle hooks they care
about. Hooks are plain methods - there is no metaclass or ``__init_subclass__``
magic rewriting them, so behavior is explicit and debuggable. Error handling is
owned by the build's hook bus (:class:`core.hooks.HookBus`, strict vs lenient),
not by each plugin. Plugins are enabled in ``extensions.enabled`` next to
extension packages (the old top-level ``plugins:`` list still works).
"""

from __future__ import annotations

import logging
from abc import ABC
from typing import Any

# One event vocabulary for plugins and extensions; re-exported here so
# ``from plugins.base_plugin import LifecycleEvent`` keeps working.
from wg_contracts.extension import Extension
from wg_contracts.hooks import LifecycleEvent

__all__ = ["BasePlugin", "LifecycleEvent"]


class BasePlugin(Extension, ABC):
    """Base class for all plugins: an :class:`~wg_contracts.Extension` with hooks only.

    Since 0.10 there is one extension API; new code can subclass
    ``wg_contracts.Extension`` directly and define only the hooks it needs.
    ``BasePlugin`` stays for the built-in plugins and existing ones.

    Override any subset of the lifecycle hooks below. Hooks receive keyword
    arguments describing the current build state (commonly ``site``, ``config``,
    ``fs_manager`` and ``page``). Returning a value is only meaningful for the
    "collect" hooks (``inject_css``, ``inject_js``, ``modify_context``,
    ``modify_template_context``).
    """

    def __init__(self) -> None:
        self.logger = logging.getLogger(f"plugin.{self.__class__.__name__}")

    def after_config_loaded(self, **kwargs: Any) -> Any:
        """Called after configuration is loaded and managers are created."""

    def before_build(self, **kwargs: Any) -> Any:
        """Called before the site build starts."""

    def after_collections_loaded(self, **kwargs: Any) -> Any:
        """Called after collections/documents are discovered."""

    def before_page_parsed(self, **kwargs: Any) -> Any:
        """Called before a Page object is created and parsed."""

    def after_page_parsed(self, **kwargs: Any) -> Any:
        """Called after a Page object is created and parsed."""

    def after_document_loaded(self, **kwargs: Any) -> Any:
        """Called after a source document is parsed."""

    def after_routes_built(self, **kwargs: Any) -> Any:
        """Called after output paths and public URLs are assigned."""

    def before_page_rendered(self, **kwargs: Any) -> Any:
        """Called before a Page is rendered into HTML."""

    def after_page_rendered(self, **kwargs: Any) -> Any:
        """Called after a Page is rendered into HTML."""

    def after_pages_modeled(self, **kwargs: Any) -> Any:
        """Called after content models are applied to discovered pages."""

    def after_json_export(self, **kwargs: Any) -> Any:
        """Called after JSON data export."""

    def after_frontend_targets(self, **kwargs: Any) -> Any:
        """Called after frontend targets (island bundles) are built."""

    def after_runtime_manifest(self, **kwargs: Any) -> Any:
        """Called after the runtime manifest is written."""

    def after_build(self, **kwargs: Any) -> Any:
        """Called after the whole site is built."""

    def after_pages_discovered(self, **kwargs: Any) -> Any:
        """Called after all pages are loaded but before rendering."""

    def modify_template_context(self, **kwargs: Any) -> Any:
        """Return a dict to merge into a page's template context."""

    def modify_context(self, **kwargs: Any) -> Any:
        """Alias for :meth:`modify_template_context`."""

    def inject_css(self, **kwargs: Any) -> Any:
        """Return stylesheet href(s) to inject into a page."""

    def inject_js(self, **kwargs: Any) -> Any:
        """Return script src(s) to inject into a page."""
