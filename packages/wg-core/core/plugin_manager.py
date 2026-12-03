"""Plugin discovery and loading.

Plugins and extensions are one system now:

* Both are enabled in one list, ``extensions.enabled``. An entry is a plugin
  when it names a :class:`~plugins.base_plugin.BasePlugin` subclass (a built-in
  class name such as ``SitemapPlugin``, a class an enabled extension registers
  with ``register_plugins``, or a ``"package.module:ClassName"`` reference);
  anything else is loaded as an extension package.
* Every lifecycle event goes through one dispatcher, :class:`core.hooks.HookBus`,
  which calls plugin methods and extension build hooks with the same error
  policy.

The old top-level ``plugins:`` list still works but is deprecated.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import warnings
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

from plugins.base_plugin import BasePlugin
from wg_contracts.hooks import LifecycleEvent, event_name

from .config import Config
from .errors import PluginError
from .hooks import accepted_kwargs
from .site import Site

LEGACY_PLUGINS_KEY_WARNING = (
    "The top-level 'plugins:' list is deprecated; list plugins in "
    "'extensions.enabled' next to extensions (same names, same order)."
)


def _event_name(hook: str | LifecycleEvent) -> str:
    """Backward-compatible alias of :func:`wg_contracts.hooks.event_name`."""
    return str(event_name(hook))


@cache
def builtin_plugin_classes() -> dict[str, type[BasePlugin]]:
    """Map class name -> plugin class for every plugin in the ``plugins`` package.

    Imported lazily (on first use) and cached for the process.
    """
    logger = logging.getLogger(__name__)
    plugin_package = importlib.import_module("plugins")
    plugin_dir = Path(str(plugin_package.__file__)).resolve().parent
    discovered: dict[str, type[BasePlugin]] = {}
    for path in sorted(plugin_dir.iterdir()):
        if path.suffix != ".py" or path.name == "__init__.py":
            continue
        module_name = f"{plugin_package.__name__}.{path.stem}"
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            logger.exception("Failed to import module %s", module_name)
            continue
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, BasePlugin) and obj is not BasePlugin:
                discovered[obj.__name__] = obj
    return discovered


def _import_reference(reference: str) -> Any:
    module_name, _, attr_name = reference.partition(":")
    module = importlib.import_module(module_name)
    return getattr(module, attr_name)


def resolve_plugin_class(
    name: str, registered: Mapping[str, Any] | None = None
) -> type[BasePlugin] | None:
    """Return the plugin class ``name`` refers to, or None when it is not a plugin."""
    name = str(name)
    candidate = registered.get(name) if registered else None
    if isinstance(candidate, type) and issubclass(candidate, BasePlugin):
        return candidate
    if ":" in name:
        try:
            obj = _import_reference(name)
        except (ImportError, AttributeError):
            return None
        if inspect.isclass(obj) and issubclass(obj, BasePlugin):
            return obj
        return None
    return builtin_plugin_classes().get(name)


def is_plugin_reference(name: str) -> bool:
    """True when an ``extensions.enabled`` entry names a plugin, not an extension."""
    return resolve_plugin_class(name) is not None


class PluginManager:
    """Loads the enabled plugins and runs their hook methods.

    Hook execution follows an explicit error policy: in ``strict`` mode (the
    default) a failing plugin raises :class:`core.errors.PluginError` so the
    build fails loudly; in lenient mode the error is logged and other plugins
    continue. Failures are never silently ignored.

    Build code dispatches events through :class:`core.hooks.HookBus`, which
    calls :meth:`run_hook` / :meth:`run_hook_collect` here and then the
    extension build hooks.
    """

    def __init__(
        self,
        config: Config,
        site: Site,
        *,
        strict: bool = True,
        extension_manager: Any = None,
    ) -> None:
        self.logger = logging.getLogger(__name__)
        self.config: Config = config
        self.site: Site = site
        self.strict: bool = strict
        self.extension_manager = extension_manager
        self.plugins: list[BasePlugin] = []

    def enabled_plugin_names(self) -> list[str]:
        """Plugin names in load order: legacy ``plugins:`` first, then ``extensions.enabled``."""
        names: list[str] = []
        legacy = self.config.get("plugins", [])
        if not isinstance(legacy, list):
            self.logger.warning("'plugins' should be a list in config. Skipping.")
            legacy = []
        if legacy:
            warnings.warn(LEGACY_PLUGINS_KEY_WARNING, DeprecationWarning, stacklevel=2)
            self.logger.warning(LEGACY_PLUGINS_KEY_WARNING)
        names.extend(str(name) for name in legacy)
        if self.extension_manager is not None:
            names.extend(getattr(self.extension_manager, "plugin_names", []))
        deduped: list[str] = []
        for name in names:
            if name not in deduped:
                deduped.append(name)
        return deduped

    def _registered_plugins(self) -> dict[str, Any]:
        registry = getattr(self.extension_manager, "plugin_registry", None)
        if registry is None:
            return {}
        return {name: registry.get(name) for name in registry.names()}

    def detect_and_load_plugins(self) -> list[BasePlugin]:
        """Instantiate every enabled plugin, in configuration order.

        Plugins registered by an enabled extension (``register_plugins``) are
        loaded after the explicitly listed ones, unless already listed.
        """
        registered = self._registered_plugins()
        loaded_classes: list[type[BasePlugin]] = []
        plugins_to_load: list[BasePlugin] = []

        for plugin_name in self.enabled_plugin_names():
            plugin_class = resolve_plugin_class(plugin_name, registered)
            if plugin_class is None:
                self.logger.warning(
                    "Plugin '%s' was listed in config but not found.", plugin_name
                )
                continue
            if plugin_class in loaded_classes:
                continue
            loaded_classes.append(plugin_class)
            plugins_to_load.append(plugin_class())

        for name, plugin_class in registered.items():
            if not (isinstance(plugin_class, type) and issubclass(plugin_class, BasePlugin)):
                self.logger.warning("Extension plugin '%s' is not a BasePlugin subclass.", name)
                continue
            if plugin_class in loaded_classes:
                continue
            loaded_classes.append(plugin_class)
            plugins_to_load.append(plugin_class())

        self.plugins = plugins_to_load
        return self.plugins

    def run_hook(self, hook_name: str | LifecycleEvent, *args, **kwargs) -> None:
        """Call ``hook_name`` on every loaded plugin that defines it."""
        name = event_name(hook_name)
        for plugin in self.plugins:
            method = getattr(plugin, name, None)
            if method and callable(method):
                try:
                    method(*args, **accepted_kwargs(method, kwargs))
                except Exception as exc:  # noqa: BLE001 - plugin isolation boundary
                    self._handle_hook_error(plugin, name, exc)

    def run_hook_collect(self, hook_name: str | LifecycleEvent, *args, **kwargs) -> list:
        """Call ``hook_name`` on every plugin and return the non-None results in order."""
        name = event_name(hook_name)
        results: list = []
        for plugin in self.plugins:
            method = getattr(plugin, name, None)
            if method and callable(method):
                try:
                    result = method(*args, **accepted_kwargs(method, kwargs))
                    if result is not None:
                        results.append(result)
                except Exception as exc:  # noqa: BLE001 - plugin isolation boundary
                    self._handle_hook_error(plugin, name, exc)
        return results

    def _handle_hook_error(self, plugin: BasePlugin, hook_name: str, exc: Exception) -> None:
        plugin_name = plugin.__class__.__name__
        message = f"Plugin '{plugin_name}' failed on hook '{hook_name}': {exc}"
        if self.strict:
            raise PluginError(message) from exc
        self.logger.error(message, exc_info=exc)
