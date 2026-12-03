"""Tag and category pages.

For every term used in ``tags:`` or ``categories:`` (``category:`` also
works) front matter this plugin generates a paginated listing page at
``/<route>/<term-slug>/`` and an overview of all terms at ``/<route>/``.
Persian terms keep readable slugs (``/tags/طراحی/``). Pages get
``page_tag_links`` and ``page_category_links`` (``[{name, url}]``) in their
template context.

Settings (``config.yaml``)::

    taxonomies:
      tags: {enabled: true, route: tags, per_page: 10}
      categories: {enabled: true, route: categories, per_page: 10}
"""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from core.config import Config
from core.i18n import translator_from_config
from core.l10n import (
    locale_settings_from_config,
    localize_digits,
    make_slug,
    slug_style_from_config,
)
from core.listing import (
    Pagination,
    chunk,
    make_generated_page,
    numbered_output_path,
    per_page_from,
    render_pagination,
    sort_newest_first,
    url_for_output,
)
from core.page import Page
from core.site import Site
from utils.fs_manager import FileSystemManager

from .base_plugin import BasePlugin
from .collection_indexer import hooks_from, render_page_list

TAXONOMIES = {
    "tags": {"attribute": "tags", "title_key": "taxonomy.tag_title", "index_key": "taxonomy.tags"},
    "categories": {
        "attribute": "categories",
        "title_key": "taxonomy.category_title",
        "index_key": "taxonomy.categories",
    },
}


def taxonomy_settings(config: Config, name: str) -> dict[str, Any]:
    raw = config.get(f"taxonomies.{name}", {})
    settings: dict[str, Any] = {"enabled": True, "route": name}
    if isinstance(raw, dict):
        settings.update(raw)
    elif raw is False:
        settings["enabled"] = False
    return settings


def collect_terms(pages: list[Page], attribute: str, slug_style: str) -> dict[str, dict[str, Any]]:
    """``{slug: {"name": first spelling, "pages": [...]}}`` (case-insensitive merge)."""
    terms: dict[str, dict[str, Any]] = {}
    for page in sorted(pages, key=lambda p: str(p.source_filepath)):
        for raw in getattr(page, attribute, []) or []:
            name = str(raw).strip()
            slug = make_slug(name, slug_style)
            if not name or not slug:
                continue
            entry = terms.setdefault(slug, {"name": name, "pages": []})
            if page not in entry["pages"]:
                entry["pages"].append(page)
    return terms


class TaxonomyPlugin(BasePlugin):
    """Generates tag and category listing pages."""

    def after_collections_loaded(self, **kwargs) -> None:
        site: Site = kwargs["site"]
        config: Config = kwargs["config"]
        fs_manager: FileSystemManager = kwargs["fs_manager"]
        if any(getattr(p, "is_taxonomy_page", False) for p in site.get_pages()):
            return

        output_dir = Path(config.get("build.output_directory", "./output"))
        translator = translator_from_config(config)
        digits = locale_settings_from_config(config).digits
        slug_style = slug_style_from_config(config)
        content_pages = [
            p
            for p in site.get_pages()
            if not getattr(p, "is_generated", False) and not getattr(p, "draft", False)
        ]

        for name, spec in TAXONOMIES.items():
            settings = taxonomy_settings(config, name)
            if not settings.get("enabled", True):
                continue
            terms = collect_terms(content_pages, spec["attribute"], slug_style)
            if not terms:
                continue
            route = make_slug(str(settings.get("route", name)), slug_style) or name
            per_page = per_page_from(settings)
            overview_items: list[tuple[str, str, int]] = []

            for slug in sorted(terms, key=lambda s: (terms[s]["name"].lower(), s)):
                term = terms[slug]
                first_output = output_dir / route / slug / "index.html"
                chunks = chunk(sort_newest_first(term["pages"]), per_page)
                urls = [
                    url_for_output(config, numbered_output_path(first_output, n))
                    for n in range(1, len(chunks) + 1)
                ]
                title = translator(spec["title_key"], name=term["name"])
                for number, pages_on_page in enumerate(chunks, start=1):
                    pagination = Pagination(number=number, total=len(chunks), urls=urls)
                    listing = make_generated_page(
                        config=config,
                        fs_manager=fs_manager,
                        key=f"{name}-{slug}-{number}",
                        title=title,
                        page_type=f"{name}-term",
                        layout="collection",
                        content_html=render_page_list(pages_on_page, config, translator, hooks_from(kwargs))
                        + render_pagination(pagination, translator, config),
                        output_path=numbered_output_path(first_output, number),
                    )
                    listing.is_taxonomy_page = True
                    listing.pagination = pagination
                    site.add_page(listing)
                for page in term["pages"]:
                    page.taxonomy_links.setdefault(name, []).append(
                        {"name": term["name"], "url": urls[0]}
                    )
                overview_items.append((term["name"], urls[0], len(term["pages"])))

            items_html = "".join(
                f"<li class='taxonomy-index__item'><a href='{escape(url)}'>{escape(label)}</a> "
                f"<span class='taxonomy-index__count'>"
                f"{escape(translator('taxonomy.count', count=localize_digits(count, digits)))}"
                "</span></li>"
                for label, url, count in overview_items
            )
            overview = make_generated_page(
                config=config,
                fs_manager=fs_manager,
                key=f"{name}-index",
                title=translator(spec["index_key"]),
                page_type=f"{name}-index",
                layout="collection",
                content_html=f"<ul class='taxonomy-index__list'>{items_html}</ul>",
                output_path=output_dir / route / "index.html",
            )
            overview.is_taxonomy_page = True
            site.add_page(overview)
