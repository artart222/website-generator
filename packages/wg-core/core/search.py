"""Client-side search: a JSON index written at build time and a small island.

``search.enabled`` (on by default) makes the build write ``search-index.json``
(title, URL, summary and the start of the text of every searchable page) and
copy ``assets/wg/search/search.js`` and ``search.css``. Themes place the
island with ``{{ search_box|safe }}``; it is hidden until the script runs, so
a site without JavaScript shows nothing broken. Matching happens in the
browser after the same normalization as :func:`normalize` (Persian and
Arabic letter forms, diacritics, ZWNJ, Persian/Arabic digits), so ``كتاب``
finds ``کتاب`` and ``۱۴۰۳`` finds ``1403``.

A page leaves the index with ``search: false`` or ``noindex: true`` in its
front matter; the 404 page, collection indexes and taxonomy pages are never
indexed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from utils.fs_manager import FileSystemManager

from .urls import with_base_path

STATIC_DIR = Path(__file__).resolve().parent / "static" / "search"
ASSET_DIR = Path("assets") / "wg" / "search"
INDEX_FILE = "search-index.json"
DEFAULT_TEXT_CHARS = 1500
INDEX_VERSION = 1

# Letter forms folded together for matching (kept in sync with search.js).
LETTER_MAP = {
    "\u064a": "\u06cc",  # Arabic yeh -> Persian yeh
    "\u0649": "\u06cc",  # alef maksura -> Persian yeh
    "\u0643": "\u06a9",  # Arabic kaf -> Persian keheh
    "\u0629": "\u0647",  # teh marbuta -> heh
    "\u06c0": "\u0647",  # heh with yeh above -> heh
    "\u0623": "\u0627",  # alef with hamza above -> alef
    "\u0625": "\u0627",  # alef with hamza below -> alef
    "\u0622": "\u0627",  # alef with madda -> alef
    "\u0671": "\u0627",  # alef wasla -> alef
    "\u0624": "\u0648",  # waw with hamza -> waw
}
_MARKS = re.compile("[\u064b-\u065f\u0670\u0640]")  # harakat, superscript alef, tatweel
_JOINERS = re.compile("[\u200c\u200d\u00a0\u200f\u200e]")
_SPACES = re.compile(r"\s+")
_PERSIAN_LETTER = r"[\u0621-\u064a\u0671-\u06d3]"
_STANDALONE_BEH = re.compile(rf"(^| )\u0628\u0647 (?={_PERSIAN_LETTER})")
_PERSIAN_SPACE = re.compile(f"({_PERSIAN_LETTER}) +(?={_PERSIAN_LETTER})")


def _digit(match: re.Match[str]) -> str:
    char = match.group(0)
    base = 0x06F0 if "\u06f0" <= char <= "\u06f9" else 0x0660
    return str(ord(char) - base)


def normalize(text: Any) -> str:
    """Fold ``text`` for matching; ``search.js`` applies the same steps."""
    value = unicodedata.normalize("NFKC", str(text or "")).lower()
    value = _MARKS.sub("", value)
    value = _JOINERS.sub(" ", value)
    value = re.sub("[\u06f0-\u06f9\u0660-\u0669]", _digit, value)
    value = "".join(LETTER_MAP.get(char, char) for char in value)
    return _SPACES.sub(" ", value).strip()


_PERSIAN_CHAR = re.compile(_PERSIAN_LETTER)
_LATIN_OR_DIGIT = re.compile(r"[a-z0-9]")


def compact(text: Any) -> str:
    """Fold ``text`` and collapse spaces between Persian/Arabic letters."""
    value = _STANDALONE_BEH.sub(r"\1" + "\u0628", normalize(text))
    return _PERSIAN_SPACE.sub(r"\1", value)


def compact_with_starts(text: Any) -> tuple[str, list[int]]:
    """Return ``(compact_text, word_start_offsets)`` for anchored matching.

    Collapses spaces between Persian/Arabic letters (with standalone ``به``
    contracted to ``ب``) while recording every offset where a Persian word
    originally began, so joined queries cannot match across arbitrary word
    boundaries (e.g. ``نام`` must not match ``این امروز``).
    """
    value = _STANDALONE_BEH.sub(r"\1" + "\u0628", normalize(text))
    out: list[str] = []
    starts: list[int] = []
    after_break = True
    i = 0
    length = len(value)
    while i < length:
        ch = value[i]
        if ch == " ":
            prev_persian = i > 0 and bool(_PERSIAN_CHAR.match(value[i - 1]))
            j = i
            while j < length and value[j] == " ":
                j += 1
            next_persian = j < length and bool(_PERSIAN_CHAR.match(value[j]))
            after_break = True
            if prev_persian and next_persian:
                i = j
                continue
            out.append(ch)
            i += 1
            continue
        if after_break:
            if _PERSIAN_CHAR.match(ch):
                starts.append(len(out))
                after_break = False
            else:
                after_break = not _LATIN_OR_DIGIT.match(ch)
        out.append(ch)
        i += 1
    return "".join(out), starts


def has_compact_word_match(compact_text: str, starts: list[int], needle: str) -> bool:
    """Return True if ``needle`` occurs in ``compact_text`` at a recorded word start."""
    if not needle:
        return False
    start_set = set(starts)
    offset = 0
    limit = len(compact_text) - len(needle)
    while offset <= limit:
        at = compact_text.find(needle, offset)
        if at == -1:
            return False
        if at in start_set:
            return True
        offset = at + 1
    return False


class _TextExtractor(HTMLParser):
    SKIP = frozenset({"script", "style", "template", "noscript"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif tag in {"p", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "div", "tr"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(str(html or ""))
    parser.close()
    return _SPACES.sub(" ", "".join(parser.parts)).strip()


def search_settings(config: Any) -> dict[str, Any]:
    raw = config.get("search", {})
    if raw is False:
        raw = {"enabled": False}
    if not isinstance(raw, dict):
        raw = {}
    try:
        text_chars = int(raw.get("text_chars", DEFAULT_TEXT_CHARS))
    except (TypeError, ValueError):
        text_chars = DEFAULT_TEXT_CHARS
    return {
        "enabled": raw.get("enabled", True) is not False,
        "text_chars": max(0, text_chars),
    }


def search_enabled(config: Any) -> bool:
    return bool(search_settings(config)["enabled"])


def _flag(page: Any, key: str) -> bool | None:
    for source in (
        getattr(page, "metadata", {}) or {},
        getattr(page, "model_data", {}) or {},
    ):
        if key in source:
            value = source[key]
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes", "on"}
            return bool(value)
    return None


def searchable(page: Any) -> bool:
    if getattr(page, "draft", False) or getattr(page, "is_collection_index", False):
        return False
    if _flag(page, "search") is False or _flag(page, "noindex"):
        return False
    if page.is_not_found_page():
        return False
    page_type = str(getattr(page, "page_type", "") or "")
    if page_type.endswith(("-index", "-term")):
        return False
    output = page.get_output_path()
    return output is not None and str(output).endswith(".html")


def build_index(pages: list[Any], config: Any, base_path: str) -> dict[str, Any]:
    settings = search_settings(config)
    limit = settings["text_chars"]
    entries = []
    for page in pages:
        if not searchable(page):
            continue
        text = html_to_text(getattr(page, "processed_content", "") or "")
        entry = {
            "t": str(page.title or ""),
            # Root-relative URLs already carry the base_path.
            "u": page.get_root_rel_url() or with_base_path("/", base_path),
            "s": str(
                getattr(page, "summary", "") or getattr(page, "description", "") or ""
            ),
            "x": text[:limit],
        }
        if page.collection:
            entry["c"] = str(page.collection)
        tags = list(getattr(page, "tags", []) or [])
        if tags:
            entry["k"] = tags
        entries.append(entry)
    language = str(config.get("site.language", "en") or "en")
    return {"version": INDEX_VERSION, "language": language, "pages": entries}


def write_index(
    pages: list[Any],
    config: Any,
    base_path: str,
    output_dir: Path,
    fs_manager: FileSystemManager,
) -> list[Path]:
    """Write the index and the island's files; returns the paths written."""
    index = build_index(pages, config, base_path)
    target = output_dir / INDEX_FILE
    fs_manager.write_file(
        target,
        json.dumps(index, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
    )
    written = [target]
    for name in ("search.js", "search.css"):
        destination = output_dir / ASSET_DIR / name
        fs_manager.copy_file(STATIC_DIR / name, destination)
        written.append(destination)
    return written


def stylesheet_url() -> str:
    return f"/{ASSET_DIR.as_posix()}/search.css"


def script_url() -> str:
    return f"/{ASSET_DIR.as_posix()}/search.js"


def search_box_html(translator: Any, base_path: str) -> str:
    """The island's markup (hidden until ``search.js`` shows it)."""

    def t(key: str) -> str:
        return escape(str(translator(f"search.{key}")))

    index_url = escape(with_base_path(f"/{INDEX_FILE}", base_path))
    return (
        f'<search class="wg-search" data-wg-search data-index="{index_url}"'
        f' data-msg-none="{t("no_results")}" data-msg-count="{t("results")}"'
        f' data-msg-loading="{t("loading")}" data-msg-error="{t("error")}" hidden>'
        f'<label class="wg-search__label" for="wg-search-input">{t("label")}</label>'
        '<input class="wg-search__input" id="wg-search-input" type="search"'
        f' autocomplete="off" spellcheck="false" placeholder="{t("placeholder")}"'
        ' aria-controls="wg-search-results" aria-describedby="wg-search-status">'
        '<p class="wg-search__status" id="wg-search-status" role="status"'
        ' aria-live="polite"></p>'
        f'<ul class="wg-search__results" id="wg-search-results" aria-label="{t("results_label")}"'
        " hidden></ul>"
        "</search>"
    )
