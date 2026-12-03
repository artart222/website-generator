"""Page rendering: context assembly, template resolution, and HTML output.

Extracted from the former ``Project`` god class. The page context is now built
exactly once per page (the previous implementation built the full context dict
twice - once to render blocks and once for the final render); blocks are
rendered against that single context and then attached to it.
"""

from __future__ import annotations

import logging
from typing import Any

from .build_cache import compute_build_signature
from .build_context import BuildContext
from .errors import BuildError, TemplateError
from .feeds import feed_links
from .l10n import iso_date, locale_settings_from_config
from .page import Page
from .urls import base_path_from_config, rewrite_root_relative_urls, with_base_path


def _nav_path(url: str) -> str:
    url = str(url or "").split("#", 1)[0].split("?", 1)[0]
    return url.removesuffix("index.html")


def mark_current_navigation(
    items: list[dict], page_url: str, base_path: str
) -> list[dict]:
    """Copies of ``items`` with ``is_current`` (this page) and ``is_section``
    (an ancestor of this page) for ``aria-current`` in themes."""
    here = _nav_path(page_url)
    home = _nav_path(with_base_path("/", base_path))
    marked = []
    for item in items:
        target = _nav_path(item.get("url", ""))
        is_current = bool(target) and target == here
        is_section = (
            not is_current
            and bool(target)
            and target != home
            and target.endswith("/")
            and here.startswith(target)
        )
        marked.append({**item, "is_current": is_current, "is_section": is_section})
    return marked


class PageContextBuilder:
    """Assembles the template context for a single page."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self._shared: dict[str, Any] | None = None

    def reset(self) -> None:
        """Forget the per-build shared context (called at the start of each render pass)."""
        self._shared = None

    def _shared_context(self) -> dict[str, Any]:
        """Context parts that are the same for every page, computed once per build."""
        if self._shared is None:
            ctx = self.ctx
            translator = ctx.theme_manager.get_translator()
            self._shared = {
                "stylesheets": ctx.theme_manager.get_stylesheets(),
                "scripts": ctx.theme_manager.get_scripts(),
                "theme_context": ctx.theme_manager.get_theme_context(),
                "frontend_context": ctx.frontend_manager.get_context(),
                "runtime_context": ctx.runtime_manager.get_context(),
                "extensions_context": ctx.extension_manager.get_context(),
                "base_path": base_path_from_config(ctx.config),
                "locale": locale_settings_from_config(ctx.config).as_context(),
                "translator": translator,
                "feed_links": feed_links(ctx.config, translator),
            }
        return self._shared

    def build(self, page: Page, header: str, navigation_items: list[dict]) -> dict:
        ctx = self.ctx
        shared = self._shared_context()
        stylesheets = list(shared["stylesheets"])
        scripts = list(shared["scripts"])
        layout_options = ctx.theme_manager.get_layout_options(page)
        theme_context = shared["theme_context"]

        self._collect_injected_assets(page, "inject_css", stylesheets)
        self._collect_injected_assets(page, "inject_js", scripts)

        frontend_context = shared["frontend_context"]
        runtime_context = shared["runtime_context"]
        extensions_context = shared["extensions_context"]
        bootstrap_script = frontend_context.get("frontend", {}).get("bootstrap_script", "")
        if bootstrap_script and bootstrap_script not in scripts:
            scripts.append(bootstrap_script)

        base_path = shared["base_path"]
        stylesheets = [with_base_path(url, base_path) for url in stylesheets]
        scripts = [with_base_path(url, base_path) for url in scripts]

        context = page.get_context(
            header=header,
            site=ctx.site,
            stylesheets=stylesheets,
            scripts=scripts,
            navigation_items=mark_current_navigation(
                navigation_items, page.get_root_rel_url() or "", base_path
            ),
            theme_context=theme_context,
            layout_options=layout_options,
            frontend_context=frontend_context,
            runtime_context=runtime_context,
            extensions_context=extensions_context,
        )

        context["site_base_path"] = base_path
        context.update(shared["locale"])
        context["wg_translator"] = shared["translator"]
        context["feed_links"] = list(shared["feed_links"])
        context["site_base_url"] = str(ctx.config.get("site.base_url", "") or "")
        context["page_image"] = with_base_path(context.get("page_image", ""), base_path)
        if base_path and not page.is_generated:
            # Author-written Markdown links such as "/assets/a.png" mean the
            # site root, which is "/<base_path>/..." for a sub-path deploy.
            context["content"] = rewrite_root_relative_urls(
                str(context.get("content", "")), base_path
            )

        # Render blocks against the single context, then attach the result.
        context["rendered_blocks"] = ctx.theme_manager.render_blocks(
            page.blocks, ctx.template_engine, context
        )

        self._apply_context_plugins(page, context)
        return context

    def _collect_injected_assets(self, page: Page, hook: str, sink: list[str]) -> None:
        ctx = self.ctx
        for injected in ctx.collect(hook, page=page):
            if isinstance(injected, str):
                sink.append(injected)
            elif isinstance(injected, (list, tuple)):
                sink.extend(injected)

    def _apply_context_plugins(self, page: Page, context: dict) -> None:
        ctx = self.ctx
        for hook in ("modify_context", "modify_template_context"):
            for update in ctx.collect(hook, context=context, page=page):
                if isinstance(update, dict):
                    context.update(update)


# Layout fallback chain. Every theme must provide ``document``; any other
# layout a page asks for (``product``, ``collection``, ``not_found``, or a
# custom one) falls back to ``document`` when the active theme lacks it, so
# switching themes never breaks the build.
FALLBACK_LAYOUT = "document"


class TemplateResolver:
    """Resolves which theme layout a page should render with."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self.logger = logging.getLogger(__name__)
        self._warned: set[str] = set()

    def resolve(self, page: Page) -> str:
        requested_layout = page.layout
        if not requested_layout and isinstance(page.collection_config, dict):
            requested_layout = (
                page.collection_config.get("layout")
                or page.collection_config.get("defaults", {}).get("layout")
            )

        if page.is_not_found_page():
            requested_layout = "not_found"
        elif page.is_collection_index and not requested_layout:
            requested_layout = "collection"

        if not requested_layout:
            templates_by_type = self.ctx.config.get("content.templates_by_type", {})
            if isinstance(templates_by_type, dict):
                requested_layout = templates_by_type.get(page.page_type)

        if not requested_layout:
            requested_layout = FALLBACK_LAYOUT

        return self._with_fallback(str(requested_layout), page)

    def _with_fallback(self, requested_layout: str, page: Page) -> str:
        theme_manager = self.ctx.theme_manager
        engine = self.ctx.template_engine
        has_template = getattr(engine, "has_template", None)

        template_name = theme_manager.resolve_layout(requested_layout, page)
        if has_template is None or has_template(template_name):
            return template_name

        fallback = theme_manager.resolve_layout(FALLBACK_LAYOUT, page)
        if not has_template(fallback):
            raise TemplateError(
                f"Theme '{theme_manager.theme_name}' has no '{template_name}' "
                f"layout and no '{FALLBACK_LAYOUT}' layout ({fallback}) to fall "
                "back to. Every theme must provide layouts/document.html."
            )
        if requested_layout not in self._warned:
            self._warned.add(requested_layout)
            self.logger.warning(
                "Theme '%s' has no '%s' layout; rendering those pages with '%s'.",
                theme_manager.theme_name,
                requested_layout,
                FALLBACK_LAYOUT,
            )
        return fallback


class PageRenderer:
    """Renders every page in the site to HTML and writes it to disk."""

    def __init__(self, ctx: BuildContext) -> None:
        self.ctx = ctx
        self.logger = logging.getLogger(__name__)
        self.context_builder = PageContextBuilder(ctx)
        self.template_resolver = TemplateResolver(ctx)

    def render_all(self) -> None:
        ctx = self.ctx
        self.logger.info("Rendering pages...")
        self.context_builder.reset()
        navigation_items = ctx.site.build_navigation()
        header = ctx.site.populate_header()

        cache = ctx.build_cache if ctx.incremental else None
        site_fingerprint = ""
        if cache is not None:
            cache.load()
            site_fingerprint = self._site_fingerprint(header, navigation_items)

        for page in ctx.site.pages:
            output_path = page.get_output_path()
            if output_path is None:
                raise BuildError(f"No output path assigned for page '{page.title}'")

            if cache is not None:
                cache.record_output(output_path)
            if cache is not None and self._skip_unchanged(
                page, output_path, cache, site_fingerprint
            ):
                self.logger.debug("Skipping unchanged page: %s", page.source_filepath)
                continue

            ctx.emit("before_page_rendered", page=page)

            context = self.context_builder.build(page, header, navigation_items)
            template_name = self.template_resolver.resolve(page)
            rendered_html = ctx.template_engine.render(template_name, context)

            ctx.fs_manager.write_file(output_path, rendered_html)
            self.logger.debug(
                "Rendered page: %s -> %s", page.source_filepath, output_path
            )

            ctx.emit("after_page_rendered", page=page)

    def _site_fingerprint(self, header: str, navigation_items: list[dict]) -> str:
        """Hash of what every page may show about the others (nav, listings)."""
        pages = sorted(
            (
                str(p.get_root_rel_url()),
                str(p.title),
                iso_date(p.date) or str(p.date),
                str(p.summary),
                list(p.tags),
                list(p.categories),
                str(p.page_type),
            )
            for p in self.ctx.site.pages
        )
        return compute_build_signature(
            {"header": header, "navigation": navigation_items, "pages": pages}
        )

    def _skip_unchanged(self, page, output_path, cache, site_fingerprint: str = "") -> bool:
        """Return True (and record the hash) when a page can be reused as-is."""
        key = str(output_path)
        page_hash = cache.page_hash(
            raw_content=page.raw_content,
            metadata=page.metadata,
            layout=page.layout,
            extra={
                "content": page.processed_content,
                "model": page.model_data,
                "model_name": page.model_name,
                "blocks": page.blocks,
                "url": page.get_root_rel_url(),
                "abs_url": page.get_abs_url(),
                "collection": page.collection,
                "taxonomy_links": page.taxonomy_links,
                "pagination": page.pagination.as_context() if page.pagination else None,
                "site": site_fingerprint,
            },
        )
        cache.record(key, page_hash)
        return cache.is_unchanged(key, page_hash) and output_path.exists()  # type: ignore[no-any-return]  # cache API is untyped
