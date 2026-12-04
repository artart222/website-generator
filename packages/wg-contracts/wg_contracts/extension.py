"""The one base class for everything that extends wg: :class:`Extension`."""

from __future__ import annotations


class Extension:
    """Base class for extensions (and plugins, which are extensions with hooks only).

    One class covers both former systems:

    * **Lifecycle hooks**: define a method named after any
      :class:`wg_contracts.hooks.LifecycleEvent` (``before_build``,
      ``after_page_rendered``, ``modify_template_context``, ``inject_css`` ...)
      and it runs on that event; it receives only the keyword arguments it
      names (or all of them with ``**kwargs``).
    * **Registries**: ``register_models``, ``register_frontend_targets``,
      ``register_runtime_adapters``, ``register_build_hooks``,
      ``register_cli_commands``, ``register_plugins``,
      ``register_template_engines`` and ``register_content_sources`` each get
      a registry to add to.

    Enable it in ``extensions.enabled`` by package name (an ``wg.extensions``
    entry point or a local ``wg-extension.yaml``) or as ``"module:Class"``.
    ``BaseExtension`` is the same class under its old name, and
    ``plugins.base_plugin.BasePlugin`` is a subclass that keeps the built-in
    plugins' no-op hook methods.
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


# The former name; the same class.
BaseExtension = Extension
