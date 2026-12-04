"""Extension author base class (minimal hook surface)."""

from __future__ import annotations


class BaseExtension:
    """Base class for extension packages.

    An extension registers things into the registries it is handed. Since the
    plugin and extension systems were unified, an extension can also ship
    plugins (``register_plugins``: ``registry.register(name, PluginClass)``)
    and template engines (``register_template_engines``:
    ``registry.register(name, factory)``). Build hooks registered with
    ``register_build_hooks`` receive the same lifecycle events as plugin
    methods (see :class:`wg_contracts.hooks.LifecycleEvent`).
    """

    name = ""

    def register_models(self, registry) -> None:
        return None

    def register_frontend_targets(self, registry) -> None:
        return None

    def register_runtime_adapters(self, registry) -> None:
        return None

    def register_build_hooks(self, registry) -> None:
        return None

    def register_cli_commands(self, registry) -> None:
        return None

    def register_plugins(self, registry) -> None:
        return None

    def register_template_engines(self, registry) -> None:
        return None

    def register_content_sources(self, registry) -> None:
        """``registry.register("name", factory)``; see ``ContentSourcePort``."""
        return
