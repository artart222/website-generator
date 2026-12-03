"""sitemap.xml generation.

The output is deterministic: entries are sorted by URL, duplicates are
dropped, and ``<lastmod>`` is only written for pages with a real date (never
the day of the build). Non-ASCII paths (Persian slugs) are percent-encoded as
the sitemap protocol requires, and URLs are XML-escaped. Drafts, the 404
page and pages with ``sitemap: false`` (or ``noindex: true``) in their front
matter are left out.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit
from xml.sax.saxutils import escape

from core.config import Config
from core.l10n import iso_date
from core.page import Page
from core.routing import to_abs_url
from core.site import Site
from core.urls import base_path_from_config, with_base_path

from .base_plugin import BasePlugin

SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
_SAFE_PATH_CHARS = "/:@!$&'()*+,;=-._~%"


def encode_url(url: str) -> str:
    """Percent-encode non-ASCII characters in the path, query and fragment."""
    parts = urlsplit(url)
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc.encode("idna").decode("ascii") if parts.netloc else "",
            quote(parts.path, safe=_SAFE_PATH_CHARS),
            quote(parts.query, safe=_SAFE_PATH_CHARS + "?"),
            quote(parts.fragment, safe=_SAFE_PATH_CHARS + "?"),
        )
    )


def _flag(page: Page, key: str) -> bool | None:
    for source in (getattr(page, "metadata", {}) or {}, getattr(page, "model_data", {}) or {}):
        if key in source:
            value = source[key]
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes", "on"}
            return bool(value)
    return None


def include_in_sitemap(page: Page) -> bool:
    if getattr(page, "draft", False):
        return False
    if _flag(page, "sitemap") is False or _flag(page, "noindex"):
        return False
    rel = page.get_root_rel_url() or ""
    return not (rel.endswith("/404.html") or rel.rstrip("/").endswith("/404"))


def lastmod_for(page: Page) -> str:
    page_date = getattr(page, "date", None)
    if page_date:
        return iso_date(page_date) if _looks_like_date(iso_date(page_date)) else ""
    last_modified = getattr(page, "last_modified", None)
    if isinstance(last_modified, (date, datetime)):
        return last_modified.isoformat()[:10]
    return ""


def _looks_like_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


class SitemapPlugin(BasePlugin):
    """Writes ``sitemap.xml`` for every published page."""

    def __init__(self, special_types=None):
        super().__init__()

    def after_build(self, **kwargs):
        site: Site = kwargs["site"]
        config: Config = kwargs["config"]
        output_dir = Path(config.get("build.output_directory"))
        sitemap_file = output_dir / "sitemap.xml"
        sitemap_file.write_text(build_sitemap(site, config), encoding="utf-8", newline="\n")


def build_sitemap(site: Site, config: Config) -> str:
    base_url = str(config.get("site.base_url", "")).rstrip("/")
    home_url = with_base_path("/", base_path_from_config(config))

    entries: dict[str, tuple[str, str]] = {}
    for page in site.get_pages():
        if not include_in_sitemap(page):
            continue
        rel_url = page.get_root_rel_url()
        url = page.get_abs_url() or rel_url
        if base_url and url.startswith("/"):
            url = to_abs_url(base_url, url)
        url = encode_url(url)
        priority = "1.0" if rel_url == home_url else "0.8"
        lastmod = lastmod_for(page)
        if url in entries:
            # Keep one entry per URL; prefer the one with a date.
            lastmod = lastmod or entries[url][0]
            priority = max(priority, entries[url][1])
        entries[url] = (lastmod, priority)

    lines = ["<?xml version='1.0' encoding='UTF-8'?>", f'<urlset xmlns="{SITEMAP_NAMESPACE}">']
    for url in sorted(entries):
        lastmod, priority = entries[url]
        lines.append("  <url>")
        lines.append(f"    <loc>{escape(url)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append(f"    <priority>{priority}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"
