"""URL helpers for sites served under a sub-path (``site.base_path``).

A site deployed to ``https://user.github.io/repo/`` lives under ``/repo``.
Every root-relative URL the build emits (page links, stylesheets, scripts,
images, the runtime manifest) must then start with ``/repo``. These helpers
are the single place that rule lives.

``site.base_path`` wins when it is set. Otherwise the path part of
``site.base_url`` is used, so ``base_url: https://user.github.io/repo`` alone is
enough for a GitHub Pages project site.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

# href/src/action/poster/srcset attributes that hold a root-relative URL
# ("/x" but not protocol-relative "//host").
_ROOT_RELATIVE_ATTR = re.compile(
    r"""(?P<prefix>\b(?:href|src|action|poster)\s*=\s*)(?P<quote>["'])/(?!/)""",
    re.IGNORECASE,
)


def normalize_base_path(value: Any) -> str:
    """Return ``""`` or a path like ``/repo`` (leading slash, no trailing one)."""
    text = str(value or "").strip()
    if not text:
        return ""
    if "://" in text:
        text = urlsplit(text).path
    text = "/" + text.strip("/")
    return "" if text == "/" else text


def base_path_from_config(config: Any) -> str:
    """Resolve the effective base path from ``site.base_path`` or ``site.base_url``."""
    explicit = config.get("site.base_path", None)
    if explicit not in (None, ""):
        return normalize_base_path(explicit)
    base_url = str(config.get("site.base_url", "") or "")
    if "://" not in base_url:
        return ""
    return normalize_base_path(urlsplit(base_url).path)


def with_base_path(url: Any, base_path: str) -> str:
    """Prefix a root-relative URL with ``base_path``; leave other URLs alone."""
    text = str(url or "")
    if not base_path or not text.startswith("/") or text.startswith("//"):
        return text
    return f"{base_path}{text}"


def site_origin(base_url: Any) -> str:
    """Return ``scheme://host[:port]`` of ``base_url`` (or ``""``)."""
    text = str(base_url or "").strip()
    if "://" not in text:
        return text.rstrip("/")
    parts = urlsplit(text)
    return f"{parts.scheme}://{parts.netloc}"


def absolute_url(base_url: Any, root_rel_url: str) -> str:
    """Join the site origin with a root-relative URL that already has the base path."""
    origin = site_origin(base_url)
    return f"{origin}{root_rel_url}" if origin else root_rel_url


def rewrite_root_relative_urls(html: str, base_path: str) -> str:
    """Prefix root-relative ``href``/``src``/``action``/``poster`` values in HTML.

    Used for author-written Markdown, where a link such as ``/assets/a.png``
    means "the site root", not "the domain root".
    """
    if not base_path or not html:
        return html
    return _ROOT_RELATIVE_ATTR.sub(
        lambda match: f"{match.group('prefix')}{match.group('quote')}{base_path}/",
        html,
    )


_SAFE_URL_CHARS = "/:@!$&'()*+,;=-._~%"


def encode_url(url: str) -> str:
    """Percent-encode non-ASCII characters (Persian slugs) for sitemaps and feeds."""
    parts = urlsplit(url)
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc.encode("idna").decode("ascii") if parts.netloc else "",
            quote(parts.path, safe=_SAFE_URL_CHARS),
            quote(parts.query, safe=_SAFE_URL_CHARS + "?"),
            quote(parts.fragment, safe=_SAFE_URL_CHARS + "?"),
        )
    )
