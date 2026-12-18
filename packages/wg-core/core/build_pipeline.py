"""The build pipeline: an explicit, ordered sequence of build steps.

This replaces the former ``Project.build()`` god method. Each step is a named,
single-responsibility callable operating on a shared :class:`BuildContext`, so
the build order is explicit and individually testable instead of being an
800-line method whose phase ordering is implicit.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml
from processor.highlighting import (
    ASSET_DIR as HIGHLIGHT_ASSET_DIR,
)
from processor.highlighting import (
    ASSET_NAME as HIGHLIGHT_ASSET_NAME,
)
from processor.highlighting import (
    highlight_css,
)
from processor.tailwind_processor import build_tailwind

from .assets import AssetCopier, OutputPreparer
from .build_context import BuildContext
from .content_models import ContentModelError
from .discovery import ContentDiscoverer
from .exporting import JsonExporter
from .llms import write_llms
from .rendering import PageRenderer
from .search import search_enabled, write_index
from .urls import base_path_from_config


@dataclass
class BuildStep:
    """A named build step. ``run`` mutates the shared context."""

    name: str
    run: Callable[[], None]


class BuildPipeline:
    """Runs the ordered build steps against a shared context."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self.logger = logging.getLogger("core.build")
        self.discoverer = ContentDiscoverer(ctx)
        self.renderer = PageRenderer(ctx)
        self.exporter = JsonExporter(ctx)
        self.output_preparer = OutputPreparer(ctx)
        self.asset_copier = AssetCopier(ctx)
        self.steps = self._build_steps()

    def _build_steps(self) -> list[BuildStep]:
        return [
            BuildStep("before_build_hooks", self._before_build_hooks),
            BuildStep("prepare_output_dir", self.output_preparer.prepare),
            BuildStep("fetch_runtime_catalog", self._fetch_runtime_catalog),
            BuildStep("discover_pages", self.discoverer.discover),
            BuildStep("apply_content_models", self._apply_content_models_all),
            BuildStep("after_pages_modeled_hook", self._after_pages_modeled_hook),
            BuildStep("load_site_data", self._load_site_data),
            BuildStep("assign_routes_initial", self._assign_routes),
            BuildStep(
                "after_collections_loaded_hooks", self._after_collections_loaded_hooks
            ),
            BuildStep(
                "apply_content_models_generated", self._apply_content_models_generated
            ),
            BuildStep("assign_routes_final", self._assign_routes),
            BuildStep("after_routes_built_hooks", self._after_routes_built_hooks),
            BuildStep("render_pages", self.renderer.render_all),
            BuildStep("export_json", self._export_json),
            BuildStep("build_search_index", self._build_search_index),
            BuildStep("write_llms", self._write_llms),
            BuildStep("write_highlight_css", self._write_highlight_css),
            BuildStep("build_frontend_targets", self._build_frontend_targets),
            BuildStep("emit_runtime_manifest", self._emit_runtime_manifest),
            BuildStep("build_tailwind", self._build_tailwind),
            BuildStep("copy_assets", self.asset_copier.copy),
            BuildStep("after_build_hooks", self._after_build_hooks),
            BuildStep("finalize_build_cache", self._finalize_build_cache),
        ]

    def run(self) -> None:
        self.logger.info("Build process started.")
        for step in self.steps:
            self.logger.debug("Build step: %s", step.name)
            step.run()
        self.logger.info("Build process finished successfully.")

    # -- hook steps --------------------------------------------------------

    def _before_build_hooks(self) -> None:
        self.ctx.emit("before_build")

    def _after_pages_modeled_hook(self) -> None:
        self.ctx.emit("after_pages_modeled")

    def _after_collections_loaded_hooks(self) -> None:
        self.ctx.emit("after_collections_loaded")
        self.ctx.emit("after_pages_discovered")

    def _after_routes_built_hooks(self) -> None:
        self.ctx.emit("after_routes_built")

    def _after_build_hooks(self) -> None:
        self.ctx.emit("after_build")

    # -- work steps --------------------------------------------------------

    def _finalize_build_cache(self) -> None:
        """Incremental builds: delete outputs no longer produced, save the manifest."""
        cache = self.ctx.build_cache if self.ctx.incremental else None
        if cache is None:
            return
        cache.remove_orphans()
        cache.save()

    def _build_search_index(self) -> None:
        """Write ``search-index.json`` and the search island's files (``search.enabled``)."""
        ctx = self.ctx
        if not search_enabled(ctx.config):
            return
        output_dir = Path(ctx.config.get("build.output_directory"))
        written = write_index(
            list(ctx.site.pages),
            ctx.config,
            base_path_from_config(ctx.config),
            output_dir,
            ctx.fs_manager,
        )
        cache = ctx.build_cache if ctx.incremental else None
        for path in written:
            if cache is not None:
                cache.record_output(path)
        self.logger.info("Wrote the search index (%s).", written[0])

    def _write_llms(self) -> None:
        """Write ``llms.txt`` and optionally ``llms-full.txt`` (``llms.enabled``)."""
        ctx = self.ctx
        output_dir = Path(ctx.config.get("build.output_directory"))
        written = write_llms(
            list(ctx.site.pages), ctx.config, output_dir, ctx.fs_manager
        )
        cache = ctx.build_cache if ctx.incremental else None
        for path in written:
            if cache is not None:
                cache.record_output(path)
        if written:
            self.logger.info("Wrote %s.", ", ".join(str(path) for path in written))

    def _write_highlight_css(self) -> None:
        """Write the Pygments stylesheet for ``markdown.highlight`` (skipped when disabled)."""
        ctx = self.ctx
        settings = ctx.theme_manager.highlight_settings()
        if not settings.enabled:
            return
        target = (
            Path(ctx.config.get("build.output_directory"))
            / HIGHLIGHT_ASSET_DIR
            / HIGHLIGHT_ASSET_NAME
        )
        ctx.fs_manager.write_file(target, highlight_css(settings))
        if ctx.incremental and ctx.build_cache is not None:
            ctx.build_cache.record_output(target)
        self.logger.info(
            "Wrote the highlight stylesheet (%s, %s).", target, settings.appearance
        )

    def _fetch_runtime_catalog(self) -> None:
        ctx = self.ctx
        snapshot_data, output_path = ctx.runtime_manager.fetch_catalog_snapshot()
        if snapshot_data is None:
            self.logger.debug(
                "Runtime catalog snapshot fetching is disabled or not configured."
            )
            return
        ctx.runtime_catalog_snapshot = snapshot_data
        if output_path is not None:
            self.logger.info("Runtime catalog snapshot saved to %s", output_path)

    def _apply_content_models_all(self) -> None:
        self._apply_content_models(only_missing=False)

    def _apply_content_models_generated(self) -> None:
        self._apply_content_models(only_missing=True)

    def _apply_content_models(self, *, only_missing: bool) -> None:
        ctx = self.ctx
        for page in ctx.site.pages:
            if only_missing and page.model_name:
                continue
            try:
                ctx.extension_manager.model_registry.apply_to_page(page)
            except ContentModelError as exc:
                raise ContentModelError(str(exc)) from exc

    def _assign_routes(self) -> None:
        for page in self.ctx.site.pages:
            self.ctx.router.assign(page)

    def _load_site_data(self) -> None:
        ctx = self.ctx
        data_dir_value = ctx.config.get("content.data_dir")
        if not data_dir_value:
            return

        # Resolved: list_files returns absolute paths, and relative_to() below
        # needs both sides absolute (a relative data_dir used to crash).
        data_dir = Path(data_dir_value).resolve()
        if not data_dir.exists():
            self.logger.info("Data directory does not exist: %s", data_dir)
            return

        data_files = ctx.fs_manager.list_files(
            data_dir, recursive=True, extensions=[".json", ".yaml", ".yml"]
        )

        data: dict = {}
        for data_file in data_files:
            try:
                raw_content = ctx.fs_manager.read_file(data_file)
                if data_file.suffix.lower() == ".json":
                    parsed = json.loads(raw_content)
                else:
                    parsed = yaml.safe_load(raw_content)

                rel_path = data_file.relative_to(data_dir).with_suffix("")
                parts = rel_path.parts
                cursor = data
                for part in parts[:-1]:
                    cursor = cursor.setdefault(part, {})
                cursor[parts[-1]] = parsed
            except Exception:
                self.logger.exception("Failed to load data file %s", data_file)
                if ctx.strict:
                    raise

        ctx.site.set_data(data)

    def _export_json(self) -> None:
        self.exporter.export()
        self.ctx.emit("after_json_export")

    def _build_frontend_targets(self) -> None:
        ctx = self.ctx
        ctx.frontend_manager.build_targets(
            runtime_public_config=ctx.runtime_manager.build_public_config()
        )
        ctx.emit("after_frontend_targets")

    def _emit_runtime_manifest(self) -> None:
        ctx = self.ctx
        ctx.runtime_manager.emit_manifest()
        ctx.emit("after_runtime_manifest")

    def _build_tailwind(self) -> None:
        build_tailwind(self.ctx.config)
