"""Small extensions and plugins used by tests/test_unified_extensions.py."""

from __future__ import annotations

from engines.base_engine import TemplateEngine
from plugins.base_plugin import BasePlugin
from wg_contracts.extension import BaseExtension

CALLS: list[tuple[str, tuple[str, ...]]] = []


class NarrowSignaturePlugin(BasePlugin):
    """A plugin written against an older hook signature (no ``**kwargs``)."""

    __test__ = False

    def after_build(self, site, config):
        CALLS.append(("plugin.after_build", ("site", "config")))

    def inject_css(self, page):
        return "/from-plugin.css"


class ShippedPlugin(BasePlugin):
    __test__ = False

    def after_routes_built(self, **kwargs):
        CALLS.append(("shipped.after_routes_built", tuple(sorted(kwargs))))


class HookExtension(BaseExtension):
    name = "hook-extension"

    def register_build_hooks(self, registry) -> None:
        def after_build(project, site):
            CALLS.append(("extension.after_build", ("project", "site")))

        def inject_css(**kwargs):
            return "/from-extension.css"

        registry.register("after_build", after_build)
        registry.register("inject_css", inject_css)

    def register_plugins(self, registry) -> None:
        registry.register("ShippedPlugin", ShippedPlugin)


class FailingExtension(BaseExtension):
    name = "failing-extension"

    def register_build_hooks(self, registry) -> None:
        def boom(**kwargs):
            raise RuntimeError("boom")

        registry.register("after_build", boom)


class EchoEngine(TemplateEngine):
    def __init__(self, template_dirs: list[str]) -> None:
        self.template_dirs = template_dirs

    def render(self, template_name: str, context: dict) -> str:
        return f"<p>echo {template_name} {context.get('page_title', '')}</p>"

    def render_from_string(self, template_string: str, context: dict) -> str:
        return template_string


class EngineExtension(BaseExtension):
    name = "engine-extension"

    def register_template_engines(self, registry) -> None:
        registry.register("echo", EchoEngine)


def hook_extension() -> HookExtension:
    return HookExtension()


def failing_extension() -> FailingExtension:
    return FailingExtension()


def engine_extension() -> EngineExtension:
    return EngineExtension()
