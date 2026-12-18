"""Optional ``llms.txt`` and ``llms-full.txt`` output for AI agents and assistants.

The ``llms.txt`` convention (https://llmstxt.org/) gives agents a short Markdown
index of a site, plus an optional full-text file. Both are off by default::

    llms:
      enabled: false       # writes llms.txt
      full_output: false   # also writes llms-full.txt (needs enabled: true)

``llms.txt`` starts with the site name and description, then lists the
searchable pages (see :func:`core.search.searchable`) grouped by collection,
one ``- [title](absolute URL): summary`` line each. ``llms-full.txt`` has the
same header and the same pages in the same order, each introduced by a
``## title`` heading and its URL, followed by the page's Markdown body without
front matter. Links are absolute and percent-encoded exactly like
``sitemap.xml``, and the output is deterministic and UTF-8.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from utils.fs_manager import FileSystemManager

from .routing import to_abs_url
from .search import html_to_text, searchable
from .urls import encode_url

LLMS_FILE = "llms.txt"
LLMS_FULL_FILE = "llms-full.txt"
DEFAULT_SITE_NAME = "Website Generator"
OTHER_PAGES_HEADING = "Pages"
PAGE_SEPARATOR = "\n\n---\n\n"

_SPACES = re.compile(r"\s+")


def _flag(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def llms_settings(config: Any) -> dict[str, bool]:
    """Read the ``llms`` section; anything but a mapping means "off"."""
    raw = config.get("llms", {})
    if raw is True:
        raw = {"enabled": True}
    if not isinstance(raw, dict):
        raw = {}
    enabled = _flag(raw.get("enabled"), False)
    return {
        "enabled": enabled,
        "full_output": enabled and _flag(raw.get("full_output"), False),
    }


def _one_line(value: Any) -> str:
    return _SPACES.sub(" ", str(value or "")).strip()


def page_url(page: Any, config: Any) -> str:
    """Absolute, percent-encoded page URL, built like ``sitemap.xml``."""
    base_url = str(config.get("site.base_url", "") or "").rstrip("/")
    url = str(page.get_abs_url() or page.get_root_rel_url() or "")
    if base_url and url.startswith("/"):
        url = to_abs_url(base_url, url)
    return encode_url(url)


def _collections(config: Any) -> dict[str, Any]:
    collections = config.get("content.collections", {}) or {}
    return collections if isinstance(collections, dict) else {}


def _heading(name: str, pages: list[Any], collections: dict[str, Any]) -> str:
    if not name:
        return OTHER_PAGES_HEADING
    for page in pages:
        if getattr(page, "is_collection_index", False) and page.collection == name:
            title = _one_line(getattr(page, "title", ""))
            if title:
                return title
    cfg = collections.get(name)
    if isinstance(cfg, dict):
        index_cfg = cfg.get("index")
        if isinstance(index_cfg, dict):
            title = _one_line(index_cfg.get("title"))
            if title:
                return title
    return name.replace("-", " ").replace("_", " ").title()


def grouped_pages(pages: list[Any], config: Any) -> list[tuple[str, list[Any]]]:
    """Searchable pages grouped by collection, in a deterministic order.

    Collections follow the ``content.collections`` order, then any other
    collection alphabetically; pages inside a collection are sorted by URL.
    """
    groups: dict[str, list[Any]] = {}
    for page in pages:
        if searchable(page):
            groups.setdefault(str(page.collection or ""), []).append(page)
    collections = _collections(config)
    ordered = [name for name in collections if name in groups]
    ordered += sorted(name for name in groups if name not in collections)
    result = []
    for name in ordered:
        members = sorted(
            groups[name],
            key=lambda page: (page_url(page, config), _one_line(page.title)),
        )
        result.append((_heading(name, pages, collections), members))
    return result


def _header(config: Any) -> list[str]:
    name = _one_line(config.get("site.name", "")) or DEFAULT_SITE_NAME
    lines = [f"# {name}"]
    description = _one_line(config.get("site.description", ""))
    if description:
        lines += ["", f"> {description}"]
    return lines


def _entry(page: Any, config: Any) -> str:
    title = _one_line(page.title).replace("[", "\\[").replace("]", "\\]")
    line = f"- [{title}]({page_url(page, config)})"
    note = _one_line(
        getattr(page, "summary", "") or getattr(page, "description", "") or ""
    )
    return f"{line}: {note}" if note else line


def build_llms_txt(pages: list[Any], config: Any) -> str:
    """Render ``llms.txt``: the short index grouped by collection."""
    lines = _header(config)
    for heading, members in grouped_pages(pages, config):
        lines += ["", f"## {heading}", ""]
        lines += [_entry(page, config) for page in members]
    return "\n".join(lines) + "\n"


def strip_front_matter(raw: str) -> str:
    """Return the Markdown body of ``raw`` without its leading YAML block.

    Uses the same rule as the Markdown processor: the block starts on the
    first line with ``---`` and ends at the next line that is only ``---``.
    """
    text = str(raw or "").lstrip("\ufeff")
    if not text.startswith("---"):
        return text
    lines = text.splitlines()
    if len(lines) < 3:
        return text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[index + 1 :])
    return text


def _page_body(page: Any) -> str:
    raw = str(getattr(page, "raw_content", "") or "")
    if raw.strip():
        return strip_front_matter(raw).strip()
    return html_to_text(getattr(page, "processed_content", "") or "")


def build_llms_full_txt(pages: list[Any], config: Any) -> str:
    """Render ``llms-full.txt``: the full Markdown of every listed page."""
    sections = ["\n".join(_header(config))]
    for _heading_text, members in grouped_pages(pages, config):
        for page in members:
            title = _one_line(page.title) or page_url(page, config)
            section = f"## {title}\n{page_url(page, config)}"
            body = _page_body(page)
            if body:
                section += f"\n\n{body}"
            sections.append(section)
    return PAGE_SEPARATOR.join(sections) + "\n"


def write_llms(
    pages: list[Any],
    config: Any,
    output_dir: Path,
    fs_manager: FileSystemManager,
) -> list[Path]:
    """Write the enabled ``llms`` files; returns the paths written."""
    settings = llms_settings(config)
    if not settings["enabled"]:
        return []
    written: list[Path] = []
    target = output_dir / LLMS_FILE
    fs_manager.write_file(target, build_llms_txt(pages, config))
    written.append(target)
    if settings["full_output"]:
        full_target = output_dir / LLMS_FULL_FILE
        fs_manager.write_file(full_target, build_llms_full_txt(pages, config))
        written.append(full_target)
    return written
