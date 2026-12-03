"""Shared helpers for generated listing pages: pagination and page creation.

Used by the collection index, tag/category and feed plugins. Listing order is
deterministic: newest datetime first (seconds included). Date-only values
are treated as the start of that day. Title and source path break exact
ties only.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from utils.fs_manager import FileSystemManager

from .config import Config
from .i18n import Translator
from .l10n import locale_settings_from_config, localize_digits, parse_datetime, to_utc
from .page import Page
from .routing import to_root_relative_url
from .urls import base_path_from_config, with_base_path

DEFAULT_PER_PAGE = 10


def sort_key(page: Page) -> tuple:
    """Sort key: newest datetime first, then title, then source path.

    Missing dates sort last. Naive datetimes are treated as UTC so the
    order does not depend on the machine timezone.
    """
    parsed = parse_datetime(getattr(page, "date", "") or "")
    if parsed is None:
        inverted: tuple[int, ...] = (1,)
    else:
        stamp = to_utc(parsed)
        inverted = (
            0,
            -stamp.year,
            -stamp.month,
            -stamp.day,
            -stamp.hour,
            -stamp.minute,
            -stamp.second,
            -stamp.microsecond,
        )
    return (*inverted, str(page.title), str(page.source_filepath))


def sort_newest_first(pages: list[Page]) -> list[Page]:
    """Newest datetime first; exact ties broken by title, then source path."""
    return sorted(pages, key=sort_key)


def per_page_from(cfg: Any, default: int = DEFAULT_PER_PAGE) -> int:
    value = cfg.get("per_page", default) if isinstance(cfg, dict) else default
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return default


def chunk(items: list[Any], per_page: int) -> list[list[Any]]:
    if per_page <= 0 or len(items) <= per_page:
        return [items]
    return [items[i : i + per_page] for i in range(0, len(items), per_page)]


def numbered_output_path(first_output_path: Path, number: int) -> Path:
    """``blog/index.html`` -> ``blog/page/2/index.html`` for page 2."""
    if number <= 1:
        return first_output_path
    return first_output_path.parent / "page" / str(number) / "index.html"


@dataclass
class Pagination:
    number: int
    total: int
    urls: list[str]

    @property
    def prev_url(self) -> str:
        return self.urls[self.number - 2] if self.number > 1 else ""

    @property
    def next_url(self) -> str:
        return self.urls[self.number] if self.number < self.total else ""

    def as_context(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "total": self.total,
            "prev_url": self.prev_url,
            "next_url": self.next_url,
            "urls": list(self.urls),
        }


def url_for_output(config: Config, output_path: Path) -> str:
    output_dir = Path(config.get("build.output_directory", "./output"))
    return with_base_path(to_root_relative_url(output_path, output_dir), base_path_from_config(config))


def render_pagination(pagination: Pagination, translator: Translator, config: Config) -> str:
    if pagination.total <= 1:
        return ""
    digits = locale_settings_from_config(config).digits
    parts = [f"<nav class='pagination' aria-label='{escape(translator('pagination.label'))}'>"]
    if pagination.prev_url:
        parts.append(
            f"<a class='pagination__prev' rel='prev' href='{escape(pagination.prev_url)}'>"
            f"{escape(translator('pagination.newer'))}</a>"
        )
    status = translator(
        "pagination.page",
        number=localize_digits(pagination.number, digits),
        total=localize_digits(pagination.total, digits),
    )
    parts.append(f"<span class='pagination__status'>{escape(status)}</span>")
    if pagination.next_url:
        parts.append(
            f"<a class='pagination__next' rel='next' href='{escape(pagination.next_url)}'>"
            f"{escape(translator('pagination.older'))}</a>"
        )
    parts.append("</nav>")
    return "".join(parts)


def make_generated_page(
    *,
    config: Config,
    fs_manager: FileSystemManager,
    key: str,
    title: str,
    page_type: str,
    layout: str,
    content_html: str,
    output_path: Path,
    description: str = "",
    collection: str | None = None,
    collection_config: dict[str, Any] | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> Page:
    page = Page(
        source_filepath=Path("__generated__") / f"{key}.md",
        config=config,
        fs_manager=fs_manager,
    )
    page.is_generated = True
    page.collection = collection
    page.collection_config = collection_config or {}
    page.add_metadata(
        {
            "title": title,
            "type": page_type,
            "layout": layout,
            "description": description,
            **(extra_metadata or {}),
        }
    )
    page.set_page_type(page_type)
    page.set_processed_content(content_html)
    page.set_output_path(output_path)
    return page
