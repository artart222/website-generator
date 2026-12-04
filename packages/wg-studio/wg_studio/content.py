"""Pages and posts: the Markdown files under the site's collection folders.

Only files inside a configured collection folder of the site can be opened
or written, and only ``.md`` files. Deleting moves a file to the studio's
trash (:mod:`wg_studio.trash`); nothing here removes a file for good.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from core.content_files import (
    FrontMatterError,
    compose,
    join_front_matter,
    new_entry_text,
    plain_value,
    split_front_matter,
    write_text_atomic,
)
from core.l10n import make_slug

from .sitefiles import SiteInfo

KNOWN_FIELDS = ("title", "slug", "summary", "date", "draft")


class ContentError(Exception):
    """A path or file the studio refuses to touch."""


@dataclass(frozen=True)
class Collection:
    name: str
    path: Path
    config: dict[str, Any]

    @property
    def type(self) -> str:
        return str(self.config.get("type") or self.name)


@dataclass(frozen=True)
class Entry:
    collection: Collection
    file: Path
    rel: str
    title: str
    draft: bool
    date: str


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def collections(site: SiteInfo) -> list[Collection]:
    """Collections stored as files inside the site folder."""
    root = site.root.resolve()
    configured = _mapping(_mapping(site.data.get("content")).get("collections"))
    found = []
    for name, cfg in configured.items():
        if not isinstance(cfg, dict) or cfg.get("source") or not cfg.get("path"):
            continue
        path = (root / str(cfg["path"])).resolve()
        if _inside(path, root):
            found.append(Collection(str(name), path, cfg))
    return found


def owner_of(file: Path, cols: list[Collection]) -> Collection | None:
    """The most specific collection whose folder holds ``file``."""
    owners = [col for col in cols if _inside(file, col.path)]
    return max(owners, key=lambda col: len(col.path.parts), default=None)


def entries(site: SiteInfo, collection: Collection) -> list[Entry]:
    cols = collections(site)
    root = site.root.resolve()
    found: list[Entry] = []
    if not collection.path.is_dir():
        return found
    for file in sorted(collection.path.rglob("*.md")):
        resolved = file.resolve()
        if owner_of(resolved, cols) != collection or not _inside(resolved, root):
            continue
        try:
            meta, _ = split_front_matter(resolved.read_text(encoding="utf-8"))
        except (FrontMatterError, UnicodeDecodeError, OSError):
            meta = {}
        found.append(
            Entry(
                collection=collection,
                file=resolved,
                rel=resolved.relative_to(root).as_posix(),
                title=str(meta.get("title") or file.stem),
                draft=bool(meta.get("draft") is True or str(meta.get("draft")).lower() == "true"),
                date=str(meta.get("date") or ""),
            )
        )
    return found


def resolve(site: SiteInfo, rel: str) -> tuple[Collection, Path]:
    """The collection and absolute path for ``rel`` (relative to the site), or ContentError."""
    pure = PurePosixPath(rel.replace("\\", "/"))
    if not rel or pure.is_absolute() or ".." in pure.parts or pure.suffix.lower() != ".md":
        raise ContentError(rel)
    root = site.root.resolve()
    file = (root / pure).resolve()
    collection = owner_of(file, collections(site))
    if collection is None or not _inside(file, root):
        raise ContentError(rel)
    return collection, file


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(file: Path) -> tuple[dict[str, Any], str, str]:
    """``(front_matter, body, fingerprint)``; FrontMatterError when it is not YAML."""
    text = file.read_text(encoding="utf-8")
    meta, body = split_front_matter(text)
    return meta, body, fingerprint(text)


def _header_text(text: str) -> str | None:
    """The YAML between the opening and closing ``---`` lines, or None without front matter."""
    if not text.startswith("---"):
        return None
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[1:index]) + "\n"
    return None


def compose_keeping_format(current: str, front_matter: dict[str, Any], body: str) -> str:
    """The new file text, editing the current front matter in place.

    Comments, key order, quotes and indentation of the front matter are kept
    (ruamel.yaml round-trip, as for the settings files); only changed keys
    are rewritten, removed keys are dropped and new keys are added at the
    end. When that is not possible, or would not read back as exactly the
    new front matter, the whole header is written fresh as before.
    """
    from . import yamledit

    fresh = compose(front_matter, body)
    header = _header_text(current)
    if header is None or not header.strip():
        return fresh
    try:
        handler, data = yamledit.parse(header)
        for key in [key for key in data if key not in front_matter]:
            del data[key]
        expected: dict[str, Any] = {}
        for key, value in front_matter.items():
            value = plain_value(value)
            if key in data and data[key] is None and value == "":
                expected[key] = None  # an empty value stays empty, not ''
                continue
            yamledit.set_value(data, key, value)
            expected[key] = value
        text = join_front_matter(yamledit.dump(handler, data), body)
        if split_front_matter(text)[0] != split_front_matter(compose(expected, body))[0]:
            return fresh
    except (yamledit.YamlEditError, FrontMatterError, ValueError):
        return fresh
    return text


def save(file: Path, front_matter: dict[str, Any], body: str, expected: str) -> None:
    """Write the file unless someone changed it since it was opened."""
    current = file.read_text(encoding="utf-8") if file.exists() else ""
    if expected and fingerprint(current) != expected:
        raise ContentError("changed")
    write_text_atomic(file, compose_keeping_format(current, front_matter, body))


def create(site: SiteInfo, collection: Collection, title: str, slug: str = "") -> Path:
    """A new file in ``collection`` (what ``wg new`` writes). Never overwrites."""
    style = str(_mapping(site.data.get("content")).get("slug_style") or "auto")
    slug = make_slug(slug or title, style if style in {"auto", "ascii", "unicode"} else "auto")
    if not slug:
        raise ContentError("slug")
    file = collection.path / f"{slug}.md"
    if file.exists():
        raise ContentError("exists")
    write_text_atomic(file, new_entry_text(title, slug, collection.name, collection.config))
    return file


def render_preview(body: str) -> str:
    """The Markdown body as HTML, with the processor the build uses."""
    from processor.factory import create_content_processor

    return create_content_processor("md").process(body)
