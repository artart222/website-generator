from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from engines.base_engine import TemplateEngine
from engines.factory import create_template_engine
from utils.fs_manager import FileSystemManager
from wg_contracts.ports import FileSystemPort

from .build_cache import (
    TEMPLATE_SUFFIXES,
    BuildCache,
    compute_build_signature,
    hash_files,
)
from .build_context import BuildContext
from .build_pipeline import BuildPipeline
from .config import Config
from .errors import ConfigError
from .exporting import JsonExporter
from .extension_manager import ExtensionManager
from .frontend_manager import FrontendManager
from .hooks import HookBus
from .plugin_manager import PluginManager
from .rendering import PageContextBuilder, TemplateResolver
from .router import Router
from .runtime_manager import RuntimeManager
from .site import Site
from .theme_manager import ThemeManager


class Project:
    """Facade that wires the build subsystem together and runs the pipeline.

    All build work is performed by discrete collaborators operating on a shared
    :class:`~core.build_context.BuildContext`; this class only constructs them
    (the composition root for a build) and exposes a small, stable surface.
    """

    def __init__(
        self,
        config: Config,
        *,
        fs_manager: FileSystemPort | None = None,
        template_engine_factory: Callable[[str, list[str]], TemplateEngine] = create_template_engine,
        allow_output_outside_project: bool = False,
    ):
        self.logger = logging.getLogger(__name__)
        self.config: Config = config
        self.strict: bool = bool(config.get("build.strict", True))
        self.fs_manager: FileSystemPort = fs_manager or FileSystemManager()

        self.extension_manager = ExtensionManager(self.config, self.fs_manager)
        self.extension_manager.detect_and_load_extensions()
        self.site: Site = Site(self.config)
        self.router = Router(self.config)
        self.theme_manager = ThemeManager(self.config, self.fs_manager)
        self.frontend_manager = FrontendManager(
            self.config, self.fs_manager, self.extension_manager
        )
        self.runtime_manager = RuntimeManager(
            self.config, self.fs_manager, self.extension_manager, strict=self.strict
        )
        self.plugin_manager: PluginManager = PluginManager(
            self.config,
            self.site,
            strict=self.strict,
            extension_manager=self.extension_manager,
        )
        self.plugin_manager.detect_and_load_plugins()
        self.hooks = HookBus(self.plugin_manager, self.extension_manager, strict=self.strict)

        self.hooks.emit(
            "after_config_loaded",
            site=self.site,
            config=self.config,
            fs_manager=self.fs_manager,
            extension_manager=self.extension_manager,
            project=self,
        )

        template_dirs = (
            self.theme_manager.get_template_dirs()
            + self.extension_manager.get_template_dirs()
        )
        deduped_template_dirs: list[str] = []
        for template_dir in template_dirs:
            if template_dir not in deduped_template_dirs:
                deduped_template_dirs.append(template_dir)

        engine_name = str(self.config.get("build.template_engine") or "django")
        self._check_theme_engine(engine_name)
        extension_engine = self.extension_manager.template_engine_registry.get(engine_name)
        self.template_engine: TemplateEngine
        if extension_engine is not None:
            self.template_engine = extension_engine(deduped_template_dirs)
        else:
            self.template_engine = template_engine_factory(
                engine_name, deduped_template_dirs
            )

        self.incremental: bool = bool(config.get("build.incremental", False))
        build_cache = (
            self._create_build_cache(deduped_template_dirs) if self.incremental else None
        )

        self.context = BuildContext(
            config=self.config,
            fs_manager=self.fs_manager,
            site=self.site,
            router=self.router,
            theme_manager=self.theme_manager,
            plugin_manager=self.plugin_manager,
            extension_manager=self.extension_manager,
            frontend_manager=self.frontend_manager,
            runtime_manager=self.runtime_manager,
            template_engine=self.template_engine,
            strict=self.strict,
            incremental=self.incremental,
            allow_output_outside_project=allow_output_outside_project,
            build_cache=build_cache,
            project=self,
            hooks=self.hooks,
        )
        self.pipeline = BuildPipeline(self.context)

    def _check_theme_engine(self, engine_name: str) -> None:
        """Fail early when the theme is written for a different template engine.

        The Jinja engine also reads Django-engine themes (engines.django_compat).
        """
        theme_engine = str(self.theme_manager.manifest.get("engine", "django") or "django")
        if theme_engine == "django" and engine_name == "jinja":
            return
        if theme_engine != engine_name:
            raise ConfigError(
                f"Theme '{self.theme_manager.theme_name}' is written for the "
                f"'{theme_engine}' template engine, but build.template_engine is "
                f"'{engine_name}'. Use a {engine_name} theme or set "
                f"build.template_engine: {theme_engine}."
            )

    def _create_build_cache(self, template_dirs: list[str]) -> BuildCache:
        from pathlib import Path

        from .i18n import CORE_LOCALES_DIR, project_locale_dir

        output_dir = Path(self.config.get("build.output_directory"))
        theme_settings = self.config.get("theme.settings", "")
        data_dir = self.config.get("content.data_dir", "")
        signature = compute_build_signature(
            {
                "wg_version": _wg_version(),
                "config": self.config.settings,
                "theme_tokens": self.theme_manager.get_resolved_tokens(),
                "theme_presets": self.theme_manager.get_component_presets(),
                "highlight": self.theme_manager.highlight_settings().signature(),
                "theme_settings_file": hash_files([theme_settings] if theme_settings else []),
                "templates": hash_files([Path(d) for d in template_dirs], TEMPLATE_SUFFIXES),
                "locales": hash_files([CORE_LOCALES_DIR, project_locale_dir(self.config)]),
                "data": hash_files([data_dir] if data_dir else []),
            }
        )
        return BuildCache(output_dir, signature)

    def build(self) -> None:
        self.pipeline.run()

    def get_template_engine(self) -> TemplateEngine:
        return self.template_engine

    # -- thin delegations kept for callers/tests --------------------------

    @property
    def runtime_catalog_snapshot(self) -> dict[str, Any] | None:
        return self.context.runtime_catalog_snapshot

    @runtime_catalog_snapshot.setter
    def runtime_catalog_snapshot(self, value: dict[str, Any] | None) -> None:
        self.context.runtime_catalog_snapshot = value

    def _build_page_context(
        self, page, header: str, navigation_items: list[dict]
    ) -> dict:
        return PageContextBuilder(self.context).build(page, header, navigation_items)

    def _resolve_template_name(self, page) -> str:
        return TemplateResolver(self.context).resolve(page)

    def _export_json_data(self) -> None:
        JsonExporter(self.context).export()

    def _discover_and_load_pages(self) -> None:
        self.pipeline.discoverer.discover()

    def _apply_content_models(self, *, only_missing: bool = False) -> None:
        self.pipeline._apply_content_models(only_missing=only_missing)

    def _assign_routes(self) -> None:
        self.pipeline._assign_routes()


def _wg_version() -> str:
    try:
        from importlib.metadata import version

        return version("wg-core")
    except Exception:  # noqa: BLE001 - not installed (source checkout)
        return "dev"
