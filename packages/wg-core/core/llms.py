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
from html.parser import HTMLParser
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


def _markdown_body(page: Any) -> str:
    raw = str(getattr(page, "raw_content", "") or "")
    if raw.strip():
        return strip_front_matter(raw).strip()
    return html_to_text(getattr(page, "processed_content", "") or "")


def _page_body(page: Any) -> str:
    """The page text for ``llms-full.txt``.

    Regular Markdown pages give their Markdown body. Pages with front-matter
    ``blocks`` (product pages, block-driven landing pages) also get the product
    details their layout shows and the readable text of each block, in the
    order the page renders them: blocks before the body on document layouts,
    the body before the blocks on product layouts.
    """
    body = _markdown_body(page)
    blocks = _blocks_of(page)
    if not blocks:
        return body
    block_texts = [text for text in (block_to_text(block) for block in blocks) if text]
    details = product_details_text(page)
    if details:
        parts = [details, body, *block_texts]
    else:
        parts = [*block_texts, body]
    return "\n\n".join(part for part in parts if part)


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


_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "dd",
        "div",
        "dl",
        "dt",
        "fieldset",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
    }
)
_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_SKIP_TAGS = frozenset({"script", "style", "template", "noscript", "svg"})
_INLINE_SPACE = re.compile(r"[^\S\n]+")
_MANY_NEWLINES = re.compile(r"\n{3,}")


class _MarkdownTextExtractor(HTMLParser):
    """Turn an HTML fragment into readable text that keeps its line structure."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0
        self._links: list[str] = []

    def _break(self, text: str = "\n\n") -> None:
        self.parts.append(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
            return
        if self._skip:
            return
        if tag == "br":
            self._break("\n")
        elif tag in _HEADING_TAGS:
            self._break()
            self.parts.append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self._break("\n- ")
        elif tag in _BLOCK_TAGS:
            self._break()
        if tag == "a":
            href = dict(attrs).get("href") or ""
            self._links.append(href)
            self.parts.append("[")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"br", "hr"} and not self._skip:
            self._break("\n" if tag == "br" else "\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            if self._skip:
                self._skip -= 1
            return
        if self._skip:
            return
        if tag == "a":
            href = self._links.pop() if self._links else ""
            self.parts.append(f"]({href})" if href else "]")
        elif tag in _BLOCK_TAGS or tag in _HEADING_TAGS:
            self._break("\n" if tag in {"li", "dt", "dd"} else "\n\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data.replace("\n", " "))


def html_to_markdown_text(html: str) -> str:
    """Readable text of an HTML fragment: headings, lists and links kept."""
    parser = _MarkdownTextExtractor()
    parser.feed(str(html or ""))
    parser.close()
    lines = [
        _INLINE_SPACE.sub(" ", line).strip()
        for line in "".join(parser.parts).split("\n")
    ]
    text = "\n".join(lines)
    text = re.sub(r"\[\]\([^)]*\)", "", text)
    return _MANY_NEWLINES.sub("\n\n", text).strip()


def _text(value: Any) -> str:
    """A block field as text; HTML fragments become readable text."""
    if value is None or isinstance(value, bool):
        return ""
    raw = str(value).strip()
    if "<" in raw and ">" in raw:
        return html_to_markdown_text(raw)
    return raw


def _blocks_of(page: Any) -> list[dict[str, Any]]:
    blocks = getattr(page, "blocks", None) or []
    if not isinstance(blocks, list):
        return []
    return [block for block in blocks if isinstance(block, dict)]


def _action_text(action: Any) -> str:
    if not isinstance(action, dict):
        return ""
    label = _one_line(action.get("label") or action.get("text") or "")
    url = _one_line(action.get("url") or action.get("href") or "")
    if label and url:
        return f"[{label}]({url})"
    return label or url


def block_to_text(block: dict[str, Any]) -> str:
    """Readable text of one front-matter block (hero, rich_text, faq, ...)."""
    content = block.get("content")
    content = content if isinstance(content, dict) else {}
    parts: list[str] = []
    eyebrow = _one_line(content.get("eyebrow"))
    if eyebrow:
        parts.append(eyebrow)
    title = _one_line(content.get("title"))
    if title:
        parts.append(f"### {title}")
    for key in ("text", "html", "body"):
        text = _text(content.get(key))
        if text:
            parts.append(text)
    items = block.get("items", content.get("items"))
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                question = _one_line(
                    item.get("question") or item.get("title") or item.get("label")
                )
                answer = _text(
                    item.get("answer") or item.get("text") or item.get("html")
                )
                if question:
                    parts.append(f"**{question}**")
                if answer:
                    parts.append(answer)
            else:
                text = _text(item)
                if text:
                    parts.append(f"- {text}")
    actions = content.get("actions")
    links = [_action_text(a) for a in actions] if isinstance(actions, list) else []
    links.append(_action_text(content.get("action")))
    links = [link for link in links if link]
    if links:
        parts.append(" | ".join(links))
    return "\n\n".join(parts)


def _money(value: Any, currency: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        amount = (
            f"{float(value):,.0f}"
            if float(value).is_integer()
            else f"{float(value):,.2f}"
        )
    except (TypeError, ValueError):
        amount = str(value)
    code = str(currency or "").strip()
    return f"{code} {amount}" if code else amount


def _variant_lines(data: dict[str, Any], currency: Any) -> list[str]:
    variants = data.get("variants")
    if not isinstance(variants, list) or not variants:
        return []
    lines = [f"- {_one_line(data.get('variant_name')) or 'Options'}:"]
    for variant in variants:
        if not isinstance(variant, dict):
            continue
        label = _one_line(variant.get("label") or variant.get("name") or "")
        vprice = _money(variant.get("price"), currency)
        note = _one_line(variant.get("note"))
        item = label + (f" ({vprice})" if vprice else "")
        lines.append(f"  - {item}" + (f": {note}" if note else ""))
    return lines


def product_details_text(page: Any) -> str:
    """Price, description, variants and specs a product layout shows, as text."""
    data = getattr(page, "model_data", None) or getattr(page, "metadata", None) or {}
    if not isinstance(data, dict):
        return ""
    is_product = str(getattr(page, "layout", "") or "") == "product" or any(
        key in data for key in ("price", "sku", "attributes")
    )
    if not is_product:
        return ""
    lines: list[str] = []
    currency = data.get("currency", "")
    price = _money(data.get("price"), currency)
    if price:
        compare = _money(data.get("price_compare_at"), currency)
        lines.append(f"- Price: {price}" + (f" (was {compare})" if compare else ""))
    for key, label in (
        ("availability", "Availability"),
        ("sku", "SKU"),
        ("description", "Description"),
    ):
        value = _one_line(data.get(key))
        if value and not (key == "description" and value == _one_line(page.summary)):
            lines.append(
                f"- {label}: {value.replace('_', ' ') if key == 'availability' else value}"
            )
    lines += _variant_lines(data, currency)
    highlights = data.get("highlights")
    if isinstance(highlights, list) and highlights:
        lines.append("- Highlights:")
        lines += [f"  - {_one_line(h)}" for h in highlights if _one_line(h)]
    for key, label in (("shipping_note", "Shipping"), ("lead_time", "Lead time")):
        value = _one_line(data.get(key))
        if value:
            lines.append(f"- {label}: {value}")
    attributes = data.get("attributes")
    if isinstance(attributes, dict) and attributes:
        lines.append("- Details:")
        lines += [
            f"  - {_one_line(k)}: {_one_line(v)}"
            for k, v in attributes.items()
            if _one_line(v)
        ]
    return "\n".join(lines)
