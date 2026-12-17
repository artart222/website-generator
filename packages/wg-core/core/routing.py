"""Single source of truth for output-path and URL computation.

Both :class:`core.router.Router` and the thin compatibility methods on
:class:`core.page.Page` delegate here, so the path/URL rules exist in exactly
one place instead of being duplicated (and silently drifting) across the two.
"""

from __future__ import annotations

import os
from pathlib import Path

from .l10n import make_slug
from .output_guard import resolve_safe_relative_path
from .urls import absolute_url


def build_output_path(
    output_dir: Path,
    *,
    is_home: bool = False,
    is_not_found: bool = False,
    is_collection_index: bool = False,
    route_prefix: str = "",
    slug: str = "",
    collection: str | None = None,
    index_output_path: str = "",
    slug_style: str = "auto",
) -> Path:
    """Compute the output HTML path for a page."""
    if is_not_found:
        return output_dir / "404.html"

    if is_home:
        return output_dir / "index.html"

    if is_collection_index:
        if index_output_path:
            safe_candidate = resolve_safe_relative_path(
                output_dir,
                index_output_path,
                label="content.collections.index.output_path",
            )
            # Build the result from the path that was checked (whitespace
            # stripped, separators and "." segments normalized), kept
            # relative to output_dir so output_dir keeps its original form.
            candidate = safe_candidate.relative_to(Path(output_dir).resolve())
            if candidate.suffix.lower() != ".html":
                candidate = candidate / "index.html"
            return output_dir / candidate
        if route_prefix:
            return output_dir / make_slug(route_prefix, slug_style) / "index.html"
        return output_dir / make_slug(collection or "index", slug_style) / "index.html"

    segments: list[str] = []
    if route_prefix:
        segments.append(make_slug(route_prefix, slug_style))
    if slug:
        segments.append(make_slug(slug, slug_style))

    if not segments:
        return output_dir / "index.html"

    return output_dir.joinpath(*segments) / "index.html"


def to_root_relative_url(output_path: Path | None, output_dir: Path) -> str:
    """Convert an output path into a root-relative URL such as ``/blog/post/``."""
    if not output_path:
        return "/"

    output_root = Path(output_dir)
    try:
        rel_path = output_path.relative_to(output_root)
    except ValueError:
        # Path is not under the output directory; fall back to its name.
        rel_path = Path(output_path.name)

    rel_path_str = str(rel_path).replace(os.sep, "/")

    if rel_path_str == "index.html":
        return "/"
    if rel_path_str.endswith("/index.html"):
        return "/" + rel_path_str[: -len("index.html")]
    if rel_path_str.endswith("index.html"):
        return "/" + rel_path_str[: -len("index.html")]
    return "/" + rel_path_str


def to_abs_url(base_url: str, root_rel_url: str) -> str:
    """Join the site origin with a root-relative URL.

    ``root_rel_url`` already carries the site's base path (see
    :mod:`core.urls`), so only the scheme and host of ``base_url`` are used.
    """
    return absolute_url(base_url, root_rel_url)
