"""RSS 2.0 and Atom 1.0 feeds.

Feeds list the newest dated, published pages of the feed collections
(default: collections with ``type: blog``). They are deterministic: the
channel/feed date is the newest entry's date, never the build time.

Settings (``config.yaml``)::

    feeds:
      rss: feed.xml          # "" to skip RSS
      atom: atom.xml         # "" to skip Atom
      limit: 20
      collections: []        # default: every collection with type: blog
      full_content: false    # true: include the rendered HTML, not only the summary
"""

from __future__ import annotations

from datetime import datetime
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

from .config import Config
from .i18n import Translator
from .l10n import parse_date, parse_datetime, to_utc
from .listing import sort_newest_first
from .page import Page
from .routing import to_abs_url
from .urls import base_path_from_config, encode_url, with_base_path

FEED_DEFAULTS: dict[str, Any] = {
    "rss": "feed.xml",
    "atom": "atom.xml",
    "limit": 20,
    "collections": [],
    "full_content": False,
}


def feed_settings(config: Config) -> dict[str, Any]:
    settings = dict(FEED_DEFAULTS)
    raw = config.get("feeds", {})
    if isinstance(raw, dict):
        settings.update(raw)
    return settings


def feeds_enabled(config: Config) -> bool:
    plugins = config.get("plugins", []) or []
    return isinstance(plugins, list) and "FeedPlugin" in plugins


def feed_collections(config: Config) -> list[str]:
    configured = feed_settings(config).get("collections") or []
    if configured:
        return [str(name) for name in configured]
    collections = config.get("content.collections", {}) or {}
    return sorted(
        name
        for name, cfg in collections.items()
        if isinstance(cfg, dict) and str(cfg.get("type", "")) == "blog"
    )


def feed_url(config: Config, filename: str) -> str:
    return with_base_path("/" + filename.lstrip("/"), base_path_from_config(config))


def feed_links(config: Config, translator: Translator) -> list[dict[str, str]]:
    """``<link rel="alternate">`` entries for page heads."""
    if not feeds_enabled(config):
        return []
    settings = feed_settings(config)
    links = []
    if settings.get("rss"):
        links.append(
            {
                "type": "application/rss+xml",
                "href": feed_url(config, str(settings["rss"])),
                "title": translator("feed.rss"),
            }
        )
    if settings.get("atom"):
        links.append(
            {
                "type": "application/atom+xml",
                "href": feed_url(config, str(settings["atom"])),
                "title": translator("feed.atom"),
            }
        )
    return links


def feed_pages(pages: list[Page], config: Config) -> list[Page]:
    names = set(feed_collections(config))
    candidates = [
        page
        for page in pages
        if getattr(page, "collection", None) in names
        and not getattr(page, "is_generated", False)
        and not getattr(page, "draft", False)
        and parse_date(getattr(page, "date", "")) is not None
    ]
    try:
        limit = max(int(feed_settings(config).get("limit", 20)), 0)
    except (TypeError, ValueError):
        limit = 20
    ordered = sort_newest_first(candidates)
    return ordered[:limit] if limit else ordered


def _absolute(config: Config, url: str) -> str:
    base_url = str(config.get("site.base_url", "")).rstrip("/")
    if base_url and url.startswith("/"):
        url = to_abs_url(base_url, url)
    return encode_url(url)


def _page_url(page: Page, config: Config) -> str:
    return _absolute(config, page.get_abs_url() or page.get_root_rel_url())


def _datetime(page: Page) -> datetime:
    parsed = parse_datetime(page.date)
    assert parsed is not None  # feed_pages keeps dated pages only
    return to_utc(parsed).replace(microsecond=0)


def _home(config: Config) -> str:
    return _absolute(config, with_base_path("/", base_path_from_config(config)))


def _body(page: Page, full_content: bool) -> str:
    if full_content and page.processed_content:
        return str(page.processed_content)
    return str(page.summary or page.description or "")


def build_rss(pages: list[Page], config: Config, filename: str) -> str:
    settings = feed_settings(config)
    title = str(config.get("site.name", ""))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{escape(title)}</title>",
        f"    <link>{escape(_home(config))}</link>",
        f"    <description>{escape(str(config.get('site.description', '') or title))}</description>",
        f"    <language>{escape(str(config.get('site.language', 'en') or 'en'))}</language>",
        (
            f"    <atom:link href={quoteattr(_absolute(config, feed_url(config, filename)))} "
            'rel="self" type="application/rss+xml"/>'
        ),
    ]
    if pages:
        lines.append(f"    <lastBuildDate>{format_datetime(_datetime(pages[0]))}</lastBuildDate>")
    for page in pages:
        url = _page_url(page, config)
        lines += [
            "    <item>",
            f"      <title>{escape(page.title)}</title>",
            f"      <link>{escape(url)}</link>",
            f'      <guid isPermaLink="true">{escape(url)}</guid>',
            f"      <pubDate>{format_datetime(_datetime(page))}</pubDate>",
        ]
        body = _body(page, bool(settings.get("full_content")))
        if body:
            lines.append(f"      <description>{escape(body)}</description>")
        lines += [f"      <category>{escape(tag)}</category>" for tag in page.tags]
        lines.append("    </item>")
    lines += ["  </channel>", "</rss>"]
    return "\n".join(lines) + "\n"


def build_atom(pages: list[Page], config: Config, filename: str) -> str:
    settings = feed_settings(config)
    title = str(config.get("site.name", ""))
    language = str(config.get("site.language", "en") or "en")
    author = str(config.get("site.author", "") or title)
    updated = _datetime(pages[0]).isoformat().replace("+00:00", "Z")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<feed xmlns="http://www.w3.org/2005/Atom" xml:lang={quoteattr(language)}>',
        f"  <title>{escape(title)}</title>",
        f"  <id>{escape(_home(config))}</id>",
        (
            '  <link rel="self" type="application/atom+xml" '
            f"href={quoteattr(_absolute(config, feed_url(config, filename)))}/>"
        ),
        f'  <link rel="alternate" type="text/html" href={quoteattr(_home(config))}/>',
        f"  <updated>{updated}</updated>",
        f"  <author><name>{escape(author)}</name></author>",
    ]
    for page in pages:
        url = _page_url(page, config)
        stamp = _datetime(page).isoformat().replace("+00:00", "Z")
        lines += [
            "  <entry>",
            f"    <title>{escape(page.title)}</title>",
            f"    <id>{escape(url)}</id>",
            f'    <link rel="alternate" type="text/html" href={quoteattr(url)}/>',
            f"    <published>{stamp}</published>",
            f"    <updated>{stamp}</updated>",
        ]
        body = _body(page, bool(settings.get("full_content")))
        if body:
            kind = "html" if settings.get("full_content") else "text"
            lines.append(f'    <summary type="{kind}">{escape(body)}</summary>')
        lines += [f"    <category term={quoteattr(tag)}/>" for tag in page.tags]
        lines.append("  </entry>")
    lines.append("</feed>")
    return "\n".join(lines) + "\n"


def write_feeds(pages: list[Page], config: Config, output_dir: Path) -> list[Path]:
    """Write the configured feeds; nothing is written when no page qualifies."""
    selected = feed_pages(pages, config)
    if not selected:
        return []
    settings = feed_settings(config)
    written = []
    for key, builder in (("rss", build_rss), ("atom", build_atom)):
        filename = str(settings.get(key) or "")
        if not filename:
            continue
        target = output_dir / filename.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(builder(selected, config, filename), encoding="utf-8", newline="\n")
        written.append(target)
    return written
