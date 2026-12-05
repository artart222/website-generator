"""Content discovery.

Finds and loads source documents. Collections that are not folders of files
(``runtime_catalog``) are filled by extensions through the
``load_collection_entries`` hook; core never interprets their entries.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from processor.base_processor import ContentProcessor
from processor.factory import _PROCESSOR_MAP, create_content_processor
from processor.highlighting import HighlightSettings
from processor.markdown_processor import process_source_content
from wg_contracts.hooks import LifecycleEvent

from .build_context import BuildContext
from .content_sources import load_documents
from .page import Page

supported_extensions = list(_PROCESSOR_MAP.keys())

# Highlighting settings for the forked parse workers; set by the parent right
# before it forks, so each worker builds its processors with the site's settings.
_WORKER_HIGHLIGHT: HighlightSettings | None = None


class ExternalCollectionLoader:
    """Turns entries supplied by extensions into generated pages.

    Collections without a ``path`` (for example ``type: runtime_catalog``)
    have no files to read. Core does not know what their entries are; it asks
    the ``load_collection_entries`` hook, passing the catalog snapshot that a
    :class:`~wg_contracts.ports.CatalogSourcePort` fetched (if any), and makes
    one generated page per returned metadata dict. The ``wg-commerce``
    extension answers for ``runtime_catalog`` collections with products.
    """

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self.logger = logging.getLogger(__name__)

    def entries_for(
        self, collection_name: str, collection_cfg: dict
    ) -> list[dict[str, Any]] | None:
        """The metadata dicts extensions return, or None when no extension handles it."""
        results = self.ctx.collect(
            LifecycleEvent.LOAD_COLLECTION_ENTRIES,
            collection_name=collection_name,
            collection_config=collection_cfg,
            snapshot=self.ctx.runtime_catalog_snapshot,
        )
        handled = [result for result in results if isinstance(result, list)]
        if not handled:
            return None
        return [
            deepcopy(entry)
            for result in handled
            for entry in result
            if isinstance(entry, dict)
        ]

    def load_collection(
        self, collection_name: str, collection_cfg: dict, collection_path: Path | None
    ) -> None:
        ctx = self.ctx
        entries = self.entries_for(collection_name, collection_cfg)
        if entries is None:
            self.logger.warning(
                "No extension provides entries for collection '%s' (type '%s'). "
                "runtime_catalog collections need the wg-commerce extension.",
                collection_name,
                collection_cfg.get("type", ""),
            )
            return

        route_prefix = collection_cfg.get("route", {}).get("prefix", "")
        output_dir = Path(ctx.config.get("build.output_directory", "./output"))
        for page_metadata in entries:
            page = Page(Path(), ctx.config, ctx.fs_manager)
            page.is_generated = True
            page.collection = collection_name
            page.collection_config = collection_cfg
            page.metadata = page_metadata
            page._populate_attributes()
            page.page_type = str(page_metadata.get("type", "")) or page.page_type
            page.set_route_prefix(route_prefix)
            apply_collection_defaults(page, collection_cfg)

            page.processed_content = ""
            page.raw_content = ""
            page.model_data = deepcopy(page_metadata)

            if not page.get_output_path():
                page.calculate_output_path(output_dir)

            ctx.site.add_page(page)


class ContentDiscoverer:
    """Discovers source documents (and runtime catalogs) and loads them as pages."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self.logger = logging.getLogger(__name__)
        self.external_loader = ExternalCollectionLoader(ctx)

    def discover(self) -> None:
        ctx = self.ctx
        self.logger.info("Discovering and loading site content...")

        collections = ctx.config.get("content.collections")
        output_dir = Path(ctx.config.get("build.output_directory"))

        if isinstance(collections, dict) and collections:
            self._discover_collections(collections)
        else:
            self._discover_flat_source(output_dir)

    def _discover_collections(self, collections: dict) -> None:
        ctx = self.ctx
        collection_items: list[tuple[str, dict, Path | None]] = []
        for name, cfg in collections.items():
            if not isinstance(cfg, dict):
                continue
            path_value = cfg.get("path")
            collection_type = str(cfg.get("type", "")).strip()
            has_source = isinstance(cfg.get("source"), dict)
            if (
                not path_value
                and collection_type != "runtime_catalog"
                and not has_source
            ):
                continue
            if has_source:
                path_value = None
            collection_path = Path(path_value) if path_value else None
            collection_items.append((name, cfg, collection_path))

        collection_items.sort(
            key=lambda item: len(item[2].resolve().parts) if item[2] is not None else 0,
            reverse=True,
        )

        seen_paths: set[Path] = set()
        processors: dict[str, ContentProcessor] = {}
        for name, cfg, collection_path in collection_items:
            collection_type = str(cfg.get("type", "")).strip()
            if collection_type == "runtime_catalog":
                self.external_loader.load_collection(name, cfg, collection_path)
                continue
            if isinstance(cfg.get("source"), dict):
                self._discover_source_collection(name, cfg, processors)
                continue

            if collection_path is None or not collection_path.exists():
                self.logger.warning(
                    "Collection path does not exist: %s", collection_path
                )
                continue

            # Sorted so the page order is the same on every file system.
            page_filepaths = sorted(
                ctx.fs_manager.list_files(collection_path, recursive=True)
            )
            parsed = self._parse_in_parallel(
                [path for path in page_filepaths if path not in seen_paths]
            )
            for path in page_filepaths:
                if path in seen_paths:
                    continue
                seen_paths.add(path)

                ext = os.path.splitext(path)[1].lstrip(".").lower()
                if ext not in supported_extensions:
                    continue

                page = Page(path, ctx.config, ctx.fs_manager)
                page.collection = name
                page.collection_config = cfg
                page.set_route_prefix(cfg.get("route", {}).get("prefix", ""))

                ctx.emit("before_page_parsed", page=page)

                # One processor (and Markdown converter) per file type per
                # build; MarkdownProcessor resets its state for each page.
                processor = processors.get(ext)
                if processor is None:
                    processor = processors[ext] = create_content_processor(
                        ext, self.ctx.theme_manager.highlight_settings()
                    )
                page.load(processor, parsed.get(path))
                apply_collection_defaults(page, cfg)

                if page.draft:
                    self.logger.info("Skipping draft page: %s", page.source_filepath)
                    continue

                ctx.site.add_page(page)

                ctx.emit("after_document_loaded", page=page)
                ctx.emit("after_page_parsed", page=page)

    def _discover_source_collection(
        self, name: str, cfg: dict, processors: dict[str, ContentProcessor]
    ) -> None:
        """Pages for a collection read through a content source (``source:``)."""
        ctx = self.ctx
        registry = getattr(ctx.extension_manager, "content_source_registry", None)
        project_root = getattr(ctx.config, "project_root", None)
        documents = load_documents(name, cfg["source"], registry, project_root)
        self.logger.info(
            "Collection '%s': %d documents from the %s source.",
            name,
            len(documents),
            cfg["source"].get("type"),
        )
        for document in documents:
            # A name for messages and default titles; there is no such file.
            page = Page(Path(f"{name}:{document['id']}.md"), ctx.config, ctx.fs_manager)
            page.collection = name
            page.collection_config = cfg
            page.set_route_prefix(cfg.get("route", {}).get("prefix", ""))
            ctx.emit("before_page_parsed", page=page)
            body = document["body"]
            if document["format"] == "html":
                html = body
            else:
                processor = processors.get("md")
                if processor is None:
                    processor = processors["md"] = create_content_processor(
                        "md", self.ctx.theme_manager.highlight_settings()
                    )
                html = process_source_content(processor, body, page.source_filepath)
                front_matter = processor.get_metadata()
                if isinstance(front_matter, dict) and front_matter:
                    document["metadata"] = {**front_matter, **document["metadata"]}
            page.load(None, (body, html, document["metadata"]))
            page.metadata.setdefault("source_id", document["id"])
            apply_collection_defaults(page, cfg)
            if page.draft:
                self.logger.info("Skipping draft document: %s", page.source_filepath)
                continue
            ctx.site.add_page(page)
            ctx.emit("after_document_loaded", page=page)
            ctx.emit("after_page_parsed", page=page)

    def _parse_in_parallel(
        self, paths: list[Path]
    ) -> dict[Path, tuple[str, str, dict]]:
        """Convert many files at once with forked workers (``build.workers`` > 1).

        Only reading and Markdown conversion run in the workers; pages are
        still made, hooked and added in file order by this process. Returns
        an empty dict (each page is read as usual) when the build is serial.
        """
        from .rendering import parallel_mode, render_workers

        workers, mode = render_workers(self.ctx.config)
        paths = [
            path
            for path in paths
            if os.path.splitext(path)[1].lstrip(".").lower() in supported_extensions
        ]
        if workers <= 1 or len(paths) < 2 * workers or parallel_mode(mode) != "process":
            return {}
        global _WORKER_HIGHLIGHT
        _WORKER_HIGHLIGHT = self.ctx.theme_manager.highlight_settings()
        context = multiprocessing.get_context("fork")
        chunk = max(1, len(paths) // (workers * 4))
        with context.Pool(workers) as pool:
            results = pool.map(_parse_source, paths, chunksize=chunk)
        return dict(zip(paths, results, strict=True))

    def _discover_flat_source(self, output_dir: Path) -> None:
        ctx = self.ctx
        content_path = Path(ctx.config.get("content.source_directory"))
        if not content_path.exists():
            self.logger.warning("Source directory does not exist: %s", content_path)
            return

        page_filepaths = sorted(ctx.fs_manager.list_files(content_path, recursive=True))
        processors: dict[str, ContentProcessor] = {}
        for path in page_filepaths:
            ext = os.path.splitext(path)[1].lstrip(".").lower()
            if ext not in supported_extensions:
                continue

            page = Page(path, ctx.config, ctx.fs_manager)
            ctx.emit("before_page_parsed", page=page)

            processor = processors.get(ext)
            if processor is None:
                processor = processors[ext] = create_content_processor(
                        ext, self.ctx.theme_manager.highlight_settings()
                    )
            page.load(processor)
            if page.draft:
                continue

            if not page.get_output_path():
                page.calculate_output_path(output_dir)

            ctx.site.add_page(page)
            ctx.emit("after_document_loaded", page=page)
            ctx.emit("after_page_parsed", page=page)


_WORKER_PROCESSORS: dict[str, ContentProcessor] = {}


def _parse_source(path: Path) -> tuple[str, str, dict]:
    """Runs in a forked worker: ``(raw, html, metadata)`` for one file."""
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    processor = _WORKER_PROCESSORS.get(ext)
    if processor is None:
        processor = _WORKER_PROCESSORS[ext] = create_content_processor(
            ext, _WORKER_HIGHLIGHT
        )
    raw = Path(path).read_text(encoding="utf-8")
    html = process_source_content(processor, raw, path)
    metadata = processor.get_metadata()
    return raw, html, metadata if isinstance(metadata, dict) else {}


def apply_collection_defaults(page: Page, collection_cfg: dict) -> None:
    """Apply collection-level defaults (route prefix, type, layout) to a page."""
    page.set_route_prefix(collection_cfg.get("route", {}).get("prefix", ""))

    defaults = collection_cfg.get("defaults", {})
    if not isinstance(defaults, dict):
        defaults = {}

    if not page.page_type:
        collection_type = collection_cfg.get("type") or defaults.get("type")
        if collection_type:
            page.set_page_type(str(collection_type))

    if not page.layout:
        layout = (
            page.metadata.get("layout")
            or collection_cfg.get("layout")
            or defaults.get("layout")
            or page.metadata.get("template")
        )
        if layout:
            page.layout = str(layout[0] if isinstance(layout, list) else layout)

    if not page.layout_options and isinstance(defaults.get("layout_options"), dict):
        page.layout_options = deepcopy(defaults.get("layout_options", {}))
