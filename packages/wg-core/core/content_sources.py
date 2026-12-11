"""External content sources: collections filled from a CMS instead of files.

A collection with a ``source:`` mapping is read through a content source
(:class:`wg_contracts.ports.ContentSourcePort`) chosen by ``source.type``.
Core ships ``json``, which reads a JSON document from a file or an
HTTP(S) address, finds the list of entries and maps their fields to front
matter; extensions add more with ``register_content_sources``.

The documents become ordinary pages: Markdown is converted like a file in
the site folder, hooks run, models, routes, layouts and search apply.

Secrets never go in ``config.yaml``: ``headers_env`` names environment
variables whose values are sent as request headers (for example an API token).
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .errors import BuildError
from .output_guard import UnsafeOutputDirectoryError, resolve_safe_relative_path

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 15.0
MAX_BYTES = 20 * 1024 * 1024
FORMATS = ("markdown", "html")
# Front-matter keys copied from an entry when ``fields`` does not name them.
DEFAULT_FIELDS = {
    "id": "id",
    "title": "title",
    "body": "body",
    "slug": "slug",
    "date": "date",
    "summary": "summary",
    "description": "description",
    "tags": "tags",
    "categories": "categories",
    "author": "author",
    "image": "image",
    "draft": "draft",
    "layout": "layout",
}


class ContentSourceError(BuildError):
    """A content source could not be read."""


def _dig(value: Any, dotted: str) -> Any:
    """``value["a"]["b"][0]`` for ``"a.b.0"``; ``None`` when a step is missing."""
    for part in [part for part in str(dotted or "").split(".") if part]:
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            return None
    return value


def _headers(settings: dict[str, Any]) -> dict[str, str]:
    headers = {"Accept": "application/json", "User-Agent": "website-generator"}
    raw = settings.get("headers_env") or {}
    if not isinstance(raw, dict):
        raise ContentSourceError(
            "source.headers_env must map header names to variable names"
        )
    for header, variable in raw.items():
        value = os.environ.get(str(variable), "")
        if not value:
            raise ContentSourceError(
                f"source.headers_env: the environment variable {variable} is not set"
            )
        headers[str(header)] = value
    return headers


def read_json(settings: dict[str, Any], project_root: Path | None = None) -> Any:
    """The parsed JSON of ``source.url`` or ``source.path``."""
    url = str(settings.get("url") or "").strip()
    path = str(settings.get("path") or "").strip()
    if bool(url) == bool(path):
        raise ContentSourceError(
            "a json source needs exactly one of source.url or source.path"
        )
    if path:
        try:
            file = resolve_safe_relative_path(
                project_root or Path.cwd(),
                path,
                label="source.path",
            )
        except UnsafeOutputDirectoryError as exc:
            raise ContentSourceError(str(exc)) from exc
        try:
            text = file.read_text(encoding="utf-8")
        except OSError as exc:
            raise ContentSourceError(f"cannot read {file}: {exc}") from exc
        where = str(file)
    else:
        if not url.lower().startswith(("http://", "https://")):
            raise ContentSourceError(
                f"source.url must be an http(s) address, not {url!r}"
            )
        try:
            timeout = float(settings.get("timeout", DEFAULT_TIMEOUT))
        except (TypeError, ValueError):
            timeout = DEFAULT_TIMEOUT
        request = urllib.request.Request(url, headers=_headers(settings))
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = response.read(MAX_BYTES + 1)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise ContentSourceError(f"cannot fetch {url}: {exc}") from exc
        if len(data) > MAX_BYTES:
            raise ContentSourceError(
                f"{url} is larger than {MAX_BYTES // (1024 * 1024)} MB"
            )
        text = data.decode("utf-8", errors="replace")
        where = url
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ContentSourceError(f"{where} is not valid JSON: {exc}") from exc


class JsonContentSource:
    """The reference source: a JSON list of entries from a file or a URL.

    ``items`` is the dotted path to the list (``data.posts``; empty when the
    document is the list). ``fields`` maps front-matter keys to entry keys
    (dotted paths allowed); unmapped default keys are copied when present,
    and ``extra_fields: true`` copies every other top-level key too.
    """

    def __init__(self, project_root: Path | None = None) -> None:
        self.project_root = project_root

    def documents(self, settings: dict[str, Any]) -> list[dict[str, Any]]:
        data = read_json(settings, self.project_root)
        items = (
            _dig(data, str(settings.get("items") or ""))
            if settings.get("items")
            else data
        )
        if not isinstance(items, list):
            raise ContentSourceError(
                f"source.items {settings.get('items') or '(the document)'!r} is not a list"
            )
        fields = dict(DEFAULT_FIELDS)
        custom = settings.get("fields") or {}
        if not isinstance(custom, dict):
            raise ContentSourceError(
                "source.fields must map front-matter keys to entry keys"
            )
        fields.update({str(k): str(v) for k, v in custom.items()})
        body_format = str(settings.get("format", "markdown")).strip().lower()
        documents = []
        for position, item in enumerate(items):
            if not isinstance(item, dict):
                raise ContentSourceError(f"entry {position} is not an object")
            metadata: dict[str, Any] = {}
            if settings.get("extra_fields"):
                renamed = {
                    entry_key.split(".")[0]
                    for key, entry_key in fields.items()
                    if key != entry_key or key in {"id", "body"}
                }
                metadata.update(
                    {str(k): v for k, v in item.items() if k not in renamed}
                )
            for key, entry_key in fields.items():
                if key in {"id", "body"}:
                    continue
                value = _dig(item, entry_key)
                if value is not None:
                    metadata[key] = value
            identifier = _dig(item, fields["id"])
            if identifier is None:
                identifier = metadata.get("slug") or position
            body = _dig(item, fields["body"])
            documents.append(
                {
                    "id": str(identifier),
                    "body": "" if body is None else str(body),
                    "format": body_format,
                    "metadata": metadata,
                }
            )
        return documents


BUILTIN_SOURCES: dict[str, Callable[..., Any]] = {"json": JsonContentSource}


def create_source(name: str, registry: Any, project_root: Path | None) -> Any:
    factory = registry.get(name) if registry is not None else None
    if factory is not None:
        return factory()
    builtin = BUILTIN_SOURCES.get(name)
    if builtin is None:
        known = sorted(
            {*BUILTIN_SOURCES, *(registry.names() if registry is not None else [])}
        )
        raise ContentSourceError(
            f"Unknown content source type {name!r}. Known types: {', '.join(known)}."
        )
    return builtin(project_root)


def load_documents(
    collection: str, settings: dict[str, Any], registry: Any, project_root: Path | None
) -> list[dict[str, Any]]:
    """Validated documents of ``collection`` (``on_error: warn`` skips a failing source)."""
    if not isinstance(settings, dict) or not settings.get("type"):
        raise ContentSourceError(
            f"collection {collection!r}: source needs a type (e.g. json)"
        )
    source = create_source(str(settings["type"]), registry, project_root)
    try:
        raw = source.documents(dict(settings))
    except ContentSourceError as exc:
        if str(settings.get("on_error", "fail")).lower() == "warn":
            logger.warning("Collection %r: %s; building without it.", collection, exc)
            return []
        raise ContentSourceError(f"collection {collection!r}: {exc}") from exc
    documents = []
    seen: set[str] = set()
    for document in raw or []:
        if not isinstance(document, dict) or not str(document.get("id", "")).strip():
            raise ContentSourceError(
                f"collection {collection!r}: every document needs an id"
            )
        identifier = str(document["id"])
        if identifier in seen:
            raise ContentSourceError(
                f"collection {collection!r}: duplicate document id {identifier!r}"
            )
        seen.add(identifier)
        body_format = str(document.get("format") or "markdown").lower()
        if body_format not in FORMATS:
            raise ContentSourceError(
                f"collection {collection!r}, document {identifier!r}: format must be "
                f"markdown or html, not {body_format!r}"
            )
        metadata = document.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise ContentSourceError(
                f"collection {collection!r}, document {identifier!r}: metadata must be a mapping"
            )
        documents.append(
            {
                "id": identifier,
                "body": str(document.get("body") or ""),
                "format": body_format,
                "metadata": dict(metadata),
            }
        )
    return documents
