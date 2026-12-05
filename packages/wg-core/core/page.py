from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from processor.base_processor import ContentProcessor
from processor.markdown_processor import process_source_content
from utils.fs_manager import FileSystemManager

from .config import Config
from .headings import outline_body_headings
from .l10n import make_slug, slug_style_from_config
from .presentation import DEFAULT_SHARE_IMAGE, safe_image_url
from .routing import build_output_path, to_abs_url, to_root_relative_url
from .search import html_to_text
from .urls import base_path_from_config, with_base_path

if TYPE_CHECKING:
    from .site import Site


WORDS_PER_MINUTE = 200


def estimate_reading_time(body_html: str, override: object = None) -> int | None:
    """Return minutes at 200 whitespace-separated words/minute, rounded up.

    A positive integer front-matter override takes priority. Empty bodies
    without an override have no estimate.
    """
    if isinstance(override, str):
        try:
            override = int(override)
        except ValueError:
            override = None
    if isinstance(override, int) and not isinstance(override, bool) and override > 0:
        return override
    words = len(html_to_text(body_html).split())
    return (words + WORDS_PER_MINUTE - 1) // WORDS_PER_MINUTE or None


class Page:
    """Represents a source document or generated page in the build."""

    def __init__(
        self,
        source_filepath,
        config: Config,
        fs_manager: FileSystemManager | None,
    ) -> None:
        self.logger = logging.getLogger(__name__)
        self.config: Config = config
        self.source_filepath: Path = (
            Path(source_filepath) if source_filepath else Path()
        )
        self.fs_manager: FileSystemManager | None = fs_manager

        self.raw_content: str = ""
        self.processed_content: str = ""
        self.metadata: dict[str, Any] = {}
        self.title: str = ""
        self.slug: str = ""
        self.page_type: str | None = None
        self.summary: str = ""
        self.description: str = ""
        self.author: list[str] = []
        self.keywords: list[str] = []
        self.tags: list[str] = []
        self.categories: list[str] = []
        self.date: str = ""
        self.reading_time: int | None = None
        self.draft: bool = False
        self.image: str = ""
        self.collection: str | None = None
        self.collection_config: dict | None = None
        self.layout: str | None = None
        self.layout_options: dict[str, Any] = {}
        self.blocks: list[dict[str, Any]] = []
        self.islands: list[dict[str, Any]] = []
        self.route_prefix: str = ""
        self.is_generated: bool = False
        # Set by listing plugins: Pagination for paginated listings, and
        # {"tags": [{"name", "url"}], "categories": [...]} for term links.
        self.pagination: Any = None
        self.taxonomy_links: dict[str, list[dict[str, str]]] = {}
        self.is_taxonomy_page: bool = False
        self.is_collection_index: bool = False
        self.model_name: str | None = None
        self.model_data: dict[str, Any] = {}
        self.validation_errors: list[str] = []

        self.output_path: Path | None = None
        self.abs_url: str = ""
        self.root_rel_url: str = ""

    def read_source_file(self) -> None:
        if self.fs_manager is not None and self.source_filepath.is_file():
            self.raw_content = self.fs_manager.read_file(self.source_filepath)
        else:
            self.raw_content = ""

    def process_content(self, content_processor: ContentProcessor | None) -> None:
        if content_processor:
            self.processed_content = process_source_content(
                content_processor, self.raw_content, self.source_filepath
            )
        else:
            self.processed_content = self.raw_content

    def process_metadata(self, content_processor: ContentProcessor | None) -> None:
        if content_processor:
            self.metadata = content_processor.get_metadata()
        else:
            self.metadata = {}
        self._populate_attributes()

    def load(
        self,
        content_processor: ContentProcessor | None,
        parsed: tuple[str, str, dict[str, Any]] | None = None,
    ) -> None:
        """Read and convert the source file.

        ``parsed`` is ``(raw, html, metadata)`` already worked out for this
        file (by a parallel build's workers); it is used instead of reading.
        """
        self.logger.debug("Loading page from: %s", self.source_filepath)
        if parsed is not None:
            self.raw_content, self.processed_content, metadata = parsed
            self.metadata = metadata if isinstance(metadata, dict) else {}
            self._populate_attributes()
            return
        if self.fs_manager is not None and self.source_filepath.is_file():
            self.raw_content = self.fs_manager.read_file(self.source_filepath)
        else:
            self.raw_content = ""

        if content_processor:
            self.processed_content = process_source_content(
                content_processor, self.raw_content, self.source_filepath
            )
            metadata = content_processor.get_metadata()
            self.metadata = metadata if isinstance(metadata, dict) else {}
        else:
            self.processed_content = self.raw_content
            self.metadata = {}

        self._populate_attributes()

    def _populate_attributes(self) -> None:
        default_title = (
            os.path.splitext(os.path.basename(self.source_filepath))[0]
            if str(self.source_filepath)
            else "Generated Page"
        )

        self.title = str(self._first_value("title", default_title))
        self.reading_time = estimate_reading_time(
            self.processed_content, self._first_value("reading_time")
        )
        if isinstance(self.processed_content, str) and self.processed_content:
            self.processed_content = outline_body_headings(
                self.processed_content, self.title
            )
        self.summary = str(self._first_value("summary", ""))
        self.description = str(
            self._first_value("description", self._first_value("summary", ""))
        )
        self.slug = make_slug(
            str(self._first_value("slug", self.title or default_title)),
            slug_style_from_config(self.config),
        )

        page_type_value = self._first_value("type", None)
        self.page_type = str(page_type_value) if page_type_value else self.page_type

        self.author = self._ensure_string_list(
            self.metadata.get("authors", self.metadata.get("author", []))
        )
        self.keywords = self._ensure_string_list(self.metadata.get("keywords", []))
        self.tags = self._ensure_string_list(self.metadata.get("tags", []))
        self.categories = self._ensure_string_list(
            self.metadata.get("categories", self.metadata.get("category", []))
        )
        self.date = str(self._first_value("date", ""))
        self.draft = self._ensure_bool(self._first_value("draft", False))
        self.image = self.ensure_image_url_is_safe()

        layout_value = self._first_value("layout", self._first_value("template", None))
        self.layout = str(layout_value) if layout_value else self.layout

        layout_options = self.metadata.get("layout_options", {})
        self.layout_options = layout_options if isinstance(layout_options, dict) else {}

        blocks = self.metadata.get("blocks", [])
        self.blocks = blocks if isinstance(blocks, list) else []
        islands = self.metadata.get("islands", [])
        self.islands = islands if isinstance(islands, list) else []

        self.logger.debug(
            "Page attributes populated for '%s': slug=%s type=%s layout=%s",
            self.title,
            self.slug,
            self.page_type,
            self.layout,
        )

    def _first_value(self, key: str, default: Any = None) -> Any:
        value = self.metadata.get(key, default)
        if isinstance(value, list):
            if len(value) == 1:
                return value[0]
            return value
        return value

    def _ensure_string_list(self, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [str(item) for item in value]
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return [str(value)]

    def _ensure_bool(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "on"}
        return bool(value)

    def generate_abs_url(self) -> str:
        base_url = str(self.config.get("site.base_url", "")).rstrip("/")
        if not self.root_rel_url:
            self.generate_root_rel_url()

        self.abs_url = to_abs_url(base_url, self.root_rel_url)
        return self.abs_url

    def generate_root_rel_url(self) -> str:
        output_dir = Path(self.config.get("build.output_directory", "./output"))
        self.root_rel_url = with_base_path(
            to_root_relative_url(self.output_path, output_dir),
            base_path_from_config(self.config),
        )
        return self.root_rel_url

    def calculate_output_path(
        self, output_dir: Path, url_prefix: str | None = None
    ) -> Path:
        prefix = url_prefix if url_prefix is not None else self.get_route_prefix()
        self.output_path = build_output_path(
            output_dir,
            is_home=self.is_home_page(),
            is_not_found=self.is_not_found_page(),
            is_collection_index=False,
            route_prefix=prefix,
            slug=self.slug,
            slug_style=slug_style_from_config(self.config),
        )
        return self.output_path

    def set_raw_content(self, content: str) -> None:
        self.raw_content = content

    def set_processed_content(self, content: str) -> None:
        self.processed_content = content

    def add_metadata(self, inp: dict[str, Any]) -> None:
        self.metadata.update(inp)
        self._populate_attributes()

    def set_slug(self) -> None:
        slug_source = self._first_value("slug", self.title)
        self.slug = make_slug(str(slug_source), slug_style_from_config(self.config))

    def set_title(self) -> None:
        default_title = (
            os.path.splitext(os.path.basename(self.source_filepath))[0]
            if str(self.source_filepath)
            else "Generated Page"
        )
        self.title = str(self._first_value("title", default_title))
        self.reading_time = estimate_reading_time(
            self.processed_content, self._first_value("reading_time")
        )

    def set_page_type(self, page_type: str) -> None:
        self.page_type = page_type

    def set_output_path(self, output_path: Path) -> None:
        self.output_path = output_path

    def get_context(
        self,
        header: str,
        site: Site | None = None,
        stylesheets: list[str] | None = None,
        scripts: list[str] | None = None,
        navigation_items: list[dict[str, Any]] | None = None,
        theme_context: dict[str, Any] | None = None,
        rendered_blocks: str = "",
        layout_options: dict[str, Any] | None = None,
        frontend_context: dict[str, Any] | None = None,
        runtime_context: dict[str, Any] | None = None,
        extensions_context: dict[str, Any] | None = None,
    ) -> dict:
        theme_context = theme_context or {}
        layout_options = layout_options or {}
        frontend_context = frontend_context or {}
        runtime_context = runtime_context or {}
        extensions_context = extensions_context or {}

        return {
            "content": self.processed_content,
            "rendered_blocks": rendered_blocks,
            "page_title": self.get_title(),
            "page_summary": self.summary,
            "page_description": self.get_page_description(),
            "page_keywords": self.keywords,
            "page_authors": self.author,
            "page_tags": self.tags,
            "page_categories": self.categories,
            "page_tag_links": self.taxonomy_links.get("tags", []),
            "page_category_links": self.taxonomy_links.get("categories", []),
            "pagination": self.pagination.as_context() if self.pagination else None,
            "page_date": self.date,
            "page_reading_time": (
                self.reading_time
                if self.page_type in {"blog", "post"} or self.model_name == "post"
                else None
            ),
            "page_draft": self.draft,
            "site_name": self.config.get(
                "site.name", self.config.get("site_name", "Website Generator")
            ),
            "page_url": self.get_abs_url(),
            "page_image": self.metadata.get("image", DEFAULT_SHARE_IMAGE),
            "page_type": self.page_type,
            "page_layout": self.layout,
            "page_layout_options": layout_options,
            "page_blocks": self.blocks,
            "page_islands": self.islands,
            "page_frontend_islands": self.islands,
            "page_meta": self.metadata,
            "page_model_name": self.model_name,
            "page_model": self.model_data,
            "page_validation_errors": self.validation_errors,
            "page": self,
            "site": site,
            "site_data": site.data if site else {},
            "header": header,
            "navigation_items": navigation_items or [],
            "stylesheets": stylesheets or [],
            "scripts": scripts or [],
            "body_class": "",
            "container_class": "",
            "collection": self.collection,
            "collection_config": self.collection_config,
            "theme": theme_context.get("theme_name"),
            "theme_manifest": theme_context.get("theme_manifest", {}),
            "theme_settings": theme_context.get("theme_settings", {}),
            "theme_tokens": theme_context.get("theme_tokens", {}),
            "theme_component_presets": theme_context.get("theme_component_presets", {}),
            "core_blocks": theme_context.get("core_blocks", []),
            "frontend": frontend_context.get("frontend", {}),
            "runtime": runtime_context.get("runtime", {}),
            "extensions": extensions_context.get("extensions", {}),
        }

    def set_rel_url(self, rel_url: str) -> None:
        self.root_rel_url = rel_url

    def get_title(self) -> str:
        return self.title

    def get_page_description(self) -> str:
        return self.description

    def get_metadata(self) -> dict:
        return self.metadata

    def get_page_type(self) -> list[str]:
        if isinstance(self.page_type, list):
            return self.page_type
        if self.page_type is None:
            return []
        return [self.page_type]

    def get_source_filepath(self) -> Path:
        return self.source_filepath

    def get_slug(self) -> str:
        return self.slug

    def get_output_path(self) -> Path | None:
        return self.output_path

    def get_abs_url(self) -> str:
        return self.abs_url

    def get_root_rel_url(self) -> str:
        return self.root_rel_url

    def get_route_prefix(self) -> str:
        if self.route_prefix:
            return self.route_prefix
        if isinstance(self.collection_config, dict):
            route = self.collection_config.get("route", {})
            if isinstance(route, dict):
                return str(route.get("prefix", ""))
        return ""

    def set_route_prefix(self, route_prefix: str) -> None:
        self.route_prefix = route_prefix

    def is_home_page(self) -> bool:
        return self.page_type in {"index", "home"} or self.slug in {"index", "home"}

    def is_not_found_page(self) -> bool:
        return self.page_type == "404" or self.slug == "404"

    def ensure_image_url_is_safe(self) -> str:
        return safe_image_url(self.metadata.get("image"))

    def __repr__(self) -> str:
        return f"<Page title='{self.title}' slug='{self.slug}' type='{self.page_type}'>"
