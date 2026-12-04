"""The studio's trash: deleted pages, posts and theme overrides.

A deleted file is moved (copied, then removed) to
``<data dir>/trash/<id>/`` with an ``item.json`` that says where it came
from, so it can be put back. Nothing is removed for good until the owner
empties that item from the trash page. The trash is outside the site
folder, so builds never see it.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .site import studio_data_dir
from .sitefiles import SiteInfo

ITEM_ID = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$")
KINDS = ("content", "theme")


class TrashError(Exception):
    """A trash item that cannot be found, read or put back."""


@dataclass(frozen=True)
class TrashItem:
    id: str
    rel: str
    kind: str
    deleted_at: str
    deleted_by: str
    folder: Path

    @property
    def deleted_when(self) -> dt.datetime | None:
        try:
            return dt.datetime.fromisoformat(self.deleted_at)
        except ValueError:
            return None

    @property
    def file(self) -> Path:
        return self.folder / "file"

    @property
    def size(self) -> int:
        return self.file.stat().st_size if self.file.is_file() else 0


def trash_dir() -> Path:
    path = studio_data_dir() / "trash"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def site_relative(site: SiteInfo, file: Path) -> str:
    """``file`` relative to the site folder (TrashError when it is outside)."""
    root = site.root.resolve()
    resolved = file.resolve()
    if not _inside(resolved, root) or resolved == root:
        raise TrashError("outside")
    return resolved.relative_to(root).as_posix()


def move_to_trash(site: SiteInfo, file: Path, *, kind: str, actor: str) -> TrashItem:
    """Move ``file`` (inside the site) to the trash and return the new item."""
    if kind not in KINDS:
        raise ValueError(kind)
    rel = site_relative(site, file)
    source = file.resolve()
    if not source.is_file():
        raise TrashError("missing")
    now = dt.datetime.now(dt.UTC)
    item_id = f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}"
    folder = trash_dir() / item_id
    folder.mkdir()
    shutil.copy2(source, folder / "file")
    meta = {"rel": rel, "kind": kind, "deleted_at": now.isoformat(), "deleted_by": actor}
    (folder / "item.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    source.unlink()
    return _load(folder)


def _load(folder: Path) -> TrashItem:
    try:
        meta = json.loads((folder / "item.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TrashError(folder.name) from exc
    rel = str(meta.get("rel") or "")
    pure = PurePosixPath(rel)
    if not rel or pure.is_absolute() or ".." in pure.parts:
        raise TrashError(folder.name)
    return TrashItem(
        id=folder.name,
        rel=rel,
        kind=str(meta.get("kind") or "content"),
        deleted_at=str(meta.get("deleted_at") or ""),
        deleted_by=str(meta.get("deleted_by") or ""),
        folder=folder,
    )


def items() -> list[TrashItem]:
    """Everything in the trash, newest first (unreadable folders are skipped)."""
    found = []
    for folder in sorted(trash_dir().iterdir(), reverse=True):
        if folder.is_dir() and ITEM_ID.match(folder.name):
            try:
                found.append(_load(folder))
            except TrashError:
                continue
    return found


def get(item_id: str) -> TrashItem:
    if not ITEM_ID.match(item_id or ""):
        raise TrashError(item_id)
    folder = trash_dir() / item_id
    if not folder.is_dir():
        raise TrashError(item_id)
    return _load(folder)


def restore(site: SiteInfo, item_id: str) -> Path:
    """Put an item back where it was. Never overwrites a file that is there now."""
    item = get(item_id)
    root = site.root.resolve()
    target = (root / item.rel).resolve()
    if not _inside(target, root):
        raise TrashError("outside")
    if target.exists():
        raise TrashError("exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(item.file, target)
    shutil.rmtree(item.folder)
    return target


def purge(item_id: str) -> TrashItem:
    """Remove an item from the trash for good."""
    item = get(item_id)
    shutil.rmtree(item.folder)
    return item
