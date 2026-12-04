"""Images uploaded in the studio, stored in the site's assets.

Files go to ``<first build.asset_dirs entry>/uploads/`` (``source/assets/uploads``
by default), which the build copies to ``/assets/uploads/`` in the output; the
URL is what pages and products refer to. Checks come from
:mod:`wg_contracts.media`: the type is read from the file's first bytes, the
size limit is ``WG_MEDIA_MAX_BYTES``; names are safe ASCII plus a content
hash, so a file is never overwritten by different bytes.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from wg_contracts import media

from .sitefiles import SiteInfo

UPLOADS = "uploads"
DEFAULT_ASSET_DIRS = ["./source/assets"]
MediaError = media.MediaError
max_bytes = media.max_bytes


@dataclass(frozen=True)
class StoredImage:
    name: str
    url: str
    size: int


def _asset_dir(site: SiteInfo) -> Path:
    build = site.data.get("build") if isinstance(site.data.get("build"), dict) else {}
    dirs = build.get("asset_dirs") if isinstance(build, dict) else None
    if dirs is None:
        dirs = DEFAULT_ASSET_DIRS  # the build's own default
    entries = [str(entry) for entry in dirs] if isinstance(dirs, list) else [str(dirs)]
    # An empty list means the build copies no assets: nothing uploaded would be published.
    root = site.root.resolve()
    for entry in entries:
        path = (root / entry).resolve()
        if path == root or not path.is_relative_to(root):
            continue  # outside the site: the studio never writes there
        return path
    raise MediaError("storage")


def upload_dir(site: SiteInfo) -> tuple[Path, str]:
    """The folder uploads go to and the URL prefix they are served under."""
    folder = _asset_dir(site)
    return folder / UPLOADS, f"/{folder.name}/{UPLOADS}/"


def store(site: SiteInfo, upload: Any) -> StoredImage:
    """Check and save an uploaded file (Django ``UploadedFile``); raise MediaError when refused."""
    limit = media.max_bytes()
    folder, prefix = upload_dir(site)
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    head = b""
    size = 0
    handle, temp_name = tempfile.mkstemp(dir=folder, prefix=".upload-")
    try:
        with os.fdopen(handle, "wb") as out:
            for chunk in upload.chunks():
                if not head:
                    head = bytes(chunk[: media.HEAD_BYTES])
                size += len(chunk)
                if size > limit:
                    raise MediaError("size")
                digest.update(chunk)
                out.write(chunk)
        kind = media.check(str(upload.name or ""), size, head, limit=limit)
        name = media.stored_name(str(upload.name or ""), kind, digest.hexdigest())
        target = folder / name
        if target.exists():
            os.unlink(temp_name)  # the same bytes under the same name: already there
        else:
            os.chmod(temp_name, 0o644)
            os.replace(temp_name, target)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise
    return StoredImage(name=name, url=prefix + name, size=size)


def uploads(site: SiteInfo) -> list[StoredImage]:
    """Uploaded images, newest first."""
    try:
        folder, prefix = upload_dir(site)
    except MediaError:
        return []
    if not folder.is_dir():
        return []
    files = [
        path for path in folder.iterdir()
        if path.is_file() and not path.name.startswith(".")
        and path.suffix.lstrip(".").lower() in media.NAME_EXTENSIONS
    ]
    files.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return [StoredImage(name=path.name, url=prefix + path.name, size=path.stat().st_size) for path in files]


def find(site: SiteInfo, name: str) -> Path | None:
    """An uploaded file by name (for the studio's thumbnails), or None."""
    folder, _prefix = upload_dir(site)
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    path = folder / name
    return path if path.is_file() else None


def content_type(path: Path) -> str:
    kind = media.NAME_EXTENSIONS.get(path.suffix.lstrip(".").lower(), "")
    return str(media.CONTENT_TYPES.get(kind, "application/octet-stream"))


def add_to_entry(meta: dict[str, Any], body: str, *, url: str, alt: str, product: bool) -> tuple[dict[str, Any], str]:
    """Front matter and body with the image added.

    Product pages list their pictures in ``images`` (the first one is the
    main picture); other pages get the image at the end of the text.
    """
    meta = dict(meta)
    if product:
        images = meta.get("images")
        current = [str(item) for item in images] if isinstance(images, list) else ([str(images)] if images else [])
        if url not in current:
            current.append(url)
        meta["images"] = current
        return meta, body
    text = alt.replace("[", "").replace("]", "").strip()
    body = body.rstrip("\n")
    return meta, (body + "\n\n" if body else "") + f"![{text}]({url})\n"
