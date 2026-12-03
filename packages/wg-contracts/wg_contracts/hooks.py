"""Build lifecycle vocabulary shared by plugins and extensions.

Plugins (classes with hook methods) and extensions (packages that register
callables) used to have two separate, partly overlapping lists of events.
There is now one list. ``wg-core`` dispatches every event to both kinds of
participant through a single hook bus, with one error policy.
"""

from __future__ import annotations

from enum import Enum


class LifecycleEvent(str, Enum):
    """Named build lifecycle events, in the order a build emits them."""

    AFTER_CONFIG_LOADED = "after_config_loaded"
    BEFORE_BUILD = "before_build"
    BEFORE_PAGE_PARSED = "before_page_parsed"
    AFTER_DOCUMENT_LOADED = "after_document_loaded"
    AFTER_PAGE_PARSED = "after_page_parsed"
    AFTER_PAGES_MODELED = "after_pages_modeled"
    AFTER_COLLECTIONS_LOADED = "after_collections_loaded"
    AFTER_PAGES_DISCOVERED = "after_pages_discovered"
    AFTER_ROUTES_BUILT = "after_routes_built"
    BEFORE_PAGE_RENDERED = "before_page_rendered"
    AFTER_PAGE_RENDERED = "after_page_rendered"
    AFTER_JSON_EXPORT = "after_json_export"
    AFTER_FRONTEND_TARGETS = "after_frontend_targets"
    AFTER_RUNTIME_MANIFEST = "after_runtime_manifest"
    AFTER_BUILD = "after_build"
    # "Collect" events: participants return values that the build merges.
    MODIFY_CONTEXT = "modify_context"
    MODIFY_TEMPLATE_CONTEXT = "modify_template_context"
    INJECT_CSS = "inject_css"
    INJECT_JS = "inject_js"
    # Extra HTML for one card in a collection/tag/category listing. Hooks get
    # ``page``, ``locale`` and ``translator`` and return a dict with optional
    # ``meta`` and ``actions`` HTML strings (already escaped).
    COLLECTION_CARD = "collection_card"
    # Entries for a collection that is not a folder of files (for example a
    # ``runtime_catalog`` collection filled from a catalog snapshot). Hooks
    # get ``collection_name``, ``collection_config`` and ``snapshot`` (the
    # data a CatalogSourcePort returned, or None) and return a list of page
    # metadata dicts, or None when the collection is not theirs.
    LOAD_COLLECTION_ENTRIES = "load_collection_entries"


COLLECT_EVENTS = frozenset(
    {
        LifecycleEvent.MODIFY_CONTEXT.value,
        LifecycleEvent.MODIFY_TEMPLATE_CONTEXT.value,
        LifecycleEvent.INJECT_CSS.value,
        LifecycleEvent.INJECT_JS.value,
        LifecycleEvent.COLLECTION_CARD.value,
        LifecycleEvent.LOAD_COLLECTION_ENTRIES.value,
    }
)


def event_name(event: str | LifecycleEvent) -> str:
    """Return the string name of ``event`` (an enum member or a plain string)."""
    return event.value if isinstance(event, LifecycleEvent) else str(event)
