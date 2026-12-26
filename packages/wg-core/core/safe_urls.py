"""Neutralize dangerous link and image URLs in generated HTML.

Python-Markdown passes link destinations and raw HTML through unchanged, so
``[x](javascript:alert(1))`` used to become a live ``javascript:`` link.
Browsers ignore ASCII whitespace and control characters inside a URL scheme
(``java\\tscript:``, a leading ``\\x01``) and decode character references in
attribute values, so the check removes every character <= U+0020 and decodes
character references before looking at the scheme, the same way Hugo fixed
GHSA-cr4m-55q6-j7x8.

A dangerous URL (``javascript:``, ``vbscript:``, ``data:text/html`` and
``data:application/xhtml+xml``) is replaced with ``#``. ``data:image/...``
and every other scheme are left alone.
"""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

_URL_ATTRS = {
    "href",
    "src",
    "action",
    "formaction",
    "poster",
    "xlink:href",
    "data",
}
_DANGEROUS_SCHEMES = {"javascript", "vbscript"}
_DANGEROUS_DATA = ("data:text/html", "data:application/xhtml+xml")
_SCHEME = re.compile(r"^([a-z][a-z0-9+.\-]*):")
# Cheap pre-filter: nothing to do when the HTML has no URL attribute.
_MAYBE_URL = re.compile(r"\b(?:href|src|action|formaction|poster|data)\s*=", re.IGNORECASE)


def normalize_url(value: str) -> str:
    """Decode character references and drop characters <= U+0020."""
    decoded = unescape(value)
    return "".join(ch for ch in decoded if ord(ch) > 0x20).lower()


def is_dangerous_url(value: str) -> bool:
    """True when a browser would treat ``value`` as a script-capable URL."""
    normalized = normalize_url(value)
    match = _SCHEME.match(normalized)
    if not match:
        return False
    if match.group(1) in _DANGEROUS_SCHEMES:
        return True
    return normalized.startswith(_DANGEROUS_DATA)


class _UrlSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.edits: list[tuple[int, int, str]] = []
        self._line_starts = [0]

    def feed_html(self, html: str) -> None:
        self._source = html
        for match in re.finditer("\n", html):
            self._line_starts.append(match.end())
        self.feed(html)
        self.close()

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._line_starts[line - 1] + column

    def _check(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        raw = self.get_starttag_text() or ""
        start = self._offset()
        for name, value in attrs:
            if value is None or name.lower() not in _URL_ATTRS:
                continue
            if tag.lower() == "object" and name.lower() != "data":
                continue
            if name.lower() == "data" and tag.lower() != "object":
                continue
            if is_dangerous_url(value):
                span = _attribute_value_span(raw, name, value)
                if span is not None:
                    self.edits.append((start + span[0], start + span[1], "#"))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._check(tag, attrs)


def _attribute_value_span(raw: str, name: str, value: str) -> tuple[int, int] | None:
    """Find the raw span of ``name``'s value inside a start tag."""
    pattern = re.compile(
        r"\b" + re.escape(name) + r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))",
        re.IGNORECASE,
    )
    for match in pattern.finditer(raw):
        for group in (1, 2, 3):
            if match.group(group) is not None and unescape(match.group(group)) == value:
                return match.span(group)
    return None


# Characters a browser drops inside a URL before reading its scheme: every
# character up to U+0020 (``normalize_url`` removes the same ones).
_DROPPED_IN_URL = {code: None for code in range(0x21)}


def _may_contain_dangerous_url(html: str) -> bool:
    """False when no URL in ``html`` can be dangerous, so parsing can be skipped.

    Every dangerous URL contains ``javascript:``, ``vbscript:`` or ``data:`` once
    character references are decoded and dropped characters are removed.
    Without ``&`` nothing is encoded as a character reference, and dropping
    characters cannot join text across a character reference either, so the
    three tokens can be looked for directly. With ``&`` the answer is always
    "maybe", and the full parse decides.
    """
    if "&" in html:
        return True
    lowered = html.translate(_DROPPED_IN_URL).lower()
    return "javascript:" in lowered or "vbscript:" in lowered or "data:" in lowered


def neutralize_dangerous_urls(html: str) -> str:
    """Replace dangerous ``href``/``src``/... values in ``html`` with ``#``."""
    if not html or not _MAYBE_URL.search(html):
        return html
    if not _may_contain_dangerous_url(html):
        return html
    parser = _UrlSanitizer()
    parser.feed_html(html)
    if not parser.edits:
        return html
    pieces: list[str] = []
    last = 0
    for start, end, replacement in sorted(parser.edits):
        if start < last:
            continue
        pieces.append(html[last:start])
        pieces.append(replacement)
        last = end
    pieces.append(html[last:])
    return "".join(pieces)
