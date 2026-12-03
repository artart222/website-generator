from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from core.config import Config
from core.i18n import Translator, build_translator, translator_from_config
from core.l10n import (
    LocaleSettings,
    locale_settings_from_config,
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
from core.routing import build_output_path
from core.site import Site
from utils.fs_manager import FileSystemManager
from wg_contracts.hooks import LifecycleEvent

from .base_plugin import BasePlugin


def hooks_from(kwargs: dict[str, Any]) -> Any:
    """The build's hook bus from a plugin hook's keyword arguments, if any."""
    return getattr(kwargs.get("project"), "hooks", None)


def card_extras(
    hooks: Any, page: Page, config: Config, locale: LocaleSettings, translator: Translator
) -> tuple[str, str]:
    """``meta`` and ``actions`` HTML that extensions add to one listing card.

    Core cards only have a title, a summary and a details link; extensions
    (a shop extension, for example) add their own badges and buttons through
    the ``collection_card`` collect event.
    """
    if hooks is None:
        return "", ""
    meta: list[str] = []
    actions: list[str] = []
    for extra in hooks.collect(
        LifecycleEvent.COLLECTION_CARD, page=page, config=config, locale=locale, translator=translator
    ):
        if isinstance(extra, dict):
            meta.append(str(extra.get("meta") or ""))
            actions.append(str(extra.get("actions") or ""))
    return "".join(meta), "".join(actions)


def render_page_list(
    pages: list[Page], config: Config, translator: Translator, hooks: Any = None
) -> str:
    """The ``<ul>`` of page cards used by collection, tag and category listings."""
    plugin = CollectionIndexerPlugin()
    locale = locale_settings_from_config(config)
    items = "\n".join(
        plugin._render_collection_item(
            p, translator=translator, extras=card_extras(hooks, p, config, locale, translator)
        )
        for p in pages
    )
    return f"<ul class='collection-index__list'>{items}</ul>"


class CollectionIndexerPlugin(BasePlugin):
    """Generates synthetic index pages for collections with index config enabled."""

    def after_collections_loaded(self, **kwargs) -> None:
        self._generate_indexes(**kwargs)

    def after_pages_discovered(self, **kwargs) -> None:
        # Legacy hook support while the repo migrates.
        self._generate_indexes(**kwargs)

    def _generate_indexes(self, **kwargs) -> None:
        site: Site = kwargs["site"]
        config: Config = kwargs["config"]
        fs_manager: FileSystemManager = kwargs["fs_manager"]

        collections = config.get("content.collections", config.get("collections", {}))
        if not isinstance(collections, dict) or not collections:
            return

        output_dir = Path(config.get("build.output_directory", config.get("output_directory")))
        existing_indexes = {
            page.collection
            for page in site.get_pages()
            if getattr(page, "is_collection_index", False)
        }

        for name, cfg in collections.items():
            if not isinstance(cfg, dict):
                continue

            index_cfg = cfg.get("index", {})
            if not isinstance(index_cfg, dict) or not index_cfg.get("enabled", False):
                continue

            if name in existing_indexes:
                continue

            collection_pages = sort_newest_first(
                [
                    p
                    for p in site.get_pages()
                    if getattr(p, "collection", None) == name
                    and not getattr(p, "is_collection_index", False)
                    and not p.draft
                ]
            )

            translator = translator_from_config(config)
            first_output = self._index_output_path(config, output_dir, name, cfg, index_cfg)
            chunks = chunk(collection_pages, per_page_from(index_cfg))
            urls = [
                url_for_output(config, numbered_output_path(first_output, n))
                for n in range(1, len(chunks) + 1)
            ]
            title = index_cfg.get("title", f"{name.title()} Index")
            for number, pages_on_page in enumerate(chunks, start=1):
                pagination = Pagination(number=number, total=len(chunks), urls=urls)
                html_list = render_page_list(pages_on_page, config, translator, hooks_from(kwargs))
                index_page = make_generated_page(
                    config=config,
                    fs_manager=fs_manager,
                    key=f"{name}-index" if number == 1 else f"{name}-index-page-{number}",
                    title=title,
                    page_type=f"{name}-index",
                    layout=index_cfg.get("layout", "collection"),
                    description=index_cfg.get("description", ""),
                    content_html=html_list + render_pagination(pagination, translator, config),
                    output_path=numbered_output_path(first_output, number),
                    collection=name,
                    collection_config=cfg,
                )
                index_page.is_collection_index = True
                index_page.pagination = pagination
                index_page.set_route_prefix(cfg.get("route", {}).get("prefix", name))
                site.add_page(index_page)

    @staticmethod
    def _index_output_path(
        config: Config, output_dir: Path, name: str, cfg: dict, index_cfg: dict
    ) -> Path:
        return build_output_path(
            output_dir,
            is_collection_index=True,
            route_prefix=str(cfg.get("route", {}).get("prefix", name)),
            collection=name,
            index_output_path=str(index_cfg.get("output_path", "") or ""),
            slug_style=slug_style_from_config(config),
        )

    def _render_collection_item(
        self,
        page: Page,
        *,
        translator: Translator | None = None,
        extras: tuple[str, str] = ("", ""),
    ) -> str:
        translate = translator or build_translator("en", [])
        # Every interpolated value is escaped: titles, summaries and metadata
        # come from content files and must not inject markup. ``extras`` come
        # from extension hooks, which escape their own values.
        extra_meta, extra_actions = extras
        summary_html = f"<p>{escape(page.summary)}</p>" if page.summary else ""
        details_url = escape(page.get_root_rel_url())
        actions_html = (
            "<div class='collection-index__actions'>"
            f"<a class='collection-index__action' href='{details_url}'>"
            f"{escape(translate('collection.view_details'))}</a>"
            f"{extra_actions}"
            "</div>"
        )

        return (
            "<li class='collection-index__item'>"
            "<article>"
            f"<a href='{details_url}'>{escape(page.title)}</a>"
            f"{summary_html}"
            f"{extra_meta}"
            f"{actions_html}"
            "</article>"
            "</li>"
        )
