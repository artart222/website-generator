"""Keep one ``<h1>`` per page: the layout prints the title, the body starts at ``<h2>``.

Every bundled layout prints the page title as the page's ``<h1>``. Markdown
bodies often start with ``# The same title`` too (``wg new`` and older
starters wrote one), which gave screen readers two top-level headings. So,
for the body HTML of a page:

* a leading ``<h1>`` that repeats the page title is dropped;
* if the body still has an ``<h1>``, every heading moves one level down
  (``h1`` -> ``h2`` ... ``h5`` -> ``h6``; ``h6`` stays), which keeps the
  outline the author wrote.

Bodies without an ``<h1>`` are returned unchanged.
"""

from __future__ import annotations

import html
import re

_H1 = re.compile(r"<h1\b", re.IGNORECASE)
_LEADING_H1 = re.compile(r"\A\s*<h1\b[^>]*>(.*?)</h1>\s*", re.IGNORECASE | re.DOTALL)
_HEADING_TAG = re.compile(r"<(/?)h([1-6])(?=[\s>])", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def _plain(fragment: str) -> str:
    return " ".join(html.unescape(_TAG.sub("", fragment)).split()).casefold()


def outline_body_headings(body: str, title: str) -> str:
    """Return ``body`` with a duplicate title removed and headings below ``<h1>``."""
    if not body or not _H1.search(body):
        return body
    leading = _LEADING_H1.match(body)
    if leading and _plain(leading.group(1)) == _plain(title):
        body = body[leading.end() :]
    if not _H1.search(body):
        return body
    return _HEADING_TAG.sub(lambda m: f"<{m.group(1)}h{min(int(m.group(2)) + 1, 6)}", body)
