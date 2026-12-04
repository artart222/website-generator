"""Image uploads: what is accepted and what the stored file is called.

Shared by the studio (uploads into the site's assets) and the runtime
(``MediaAsset.media_file``). No dependencies: the type is read from the
first bytes of the file, never from the name or the browser's content type.

Accepted: JPEG, PNG, GIF, WebP and AVIF. SVG is refused on purpose (it can
carry scripts). The size limit is ``WG_MEDIA_MAX_BYTES`` (default 5 MB).
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Mapping

DEFAULT_MAX_BYTES = 5 * 1024 * 1024
# What the first bytes say -> the extension the stored file gets.
EXTENSIONS = {"jpeg": "jpg", "png": "png", "gif": "gif", "webp": "webp", "avif": "avif"}
# Names a browser may send for each type (``.jpeg`` and ``.jpg`` are both JPEG).
NAME_EXTENSIONS = {
    "jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif", "webp": "webp", "avif": "avif",
}
CONTENT_TYPES = {
    "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp", "avif": "image/avif",
}
HEAD_BYTES = 32


class MediaError(ValueError):
    """An upload that is refused; ``code`` says why (``type``, ``size``, ``empty``, ``mismatch``)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


def max_bytes(environ: Mapping[str, str] | None = None) -> int:
    env = os.environ if environ is None else environ
    try:
        value = int(str(env.get("WG_MEDIA_MAX_BYTES", "")).strip() or DEFAULT_MAX_BYTES)
    except ValueError:
        return DEFAULT_MAX_BYTES
    return value if value > 0 else DEFAULT_MAX_BYTES


def sniff(head: bytes) -> str | None:
    """The image type from the first bytes of a file, or None."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"):
        return "avif"
    return None


def check(name: str, size: int, head: bytes, *, limit: int | None = None) -> str:
    """Return the image type, or raise :class:`MediaError`."""
    if size <= 0:
        raise MediaError("empty")
    if size > (limit or max_bytes()):
        raise MediaError("size")
    kind = sniff(head)
    if kind is None:
        raise MediaError("type")
    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension and NAME_EXTENSIONS.get(extension) != kind:
        raise MediaError("mismatch")
    return kind


def safe_stem(name: str, *, max_length: int = 60) -> str:
    """A lowercase ASCII file stem (``a-z0-9-``) from any uploaded name."""
    stem = name.replace("\\", "/").rsplit("/", 1)[-1]
    stem = stem.rsplit(".", 1)[0] if "." in stem else stem
    ascii_text = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:max_length].strip("-") or "image"


def stored_name(name: str, kind: str, digest: str) -> str:
    """``<safe stem>-<first 10 hex of the content hash>.<ext>``: unique, never reused for other bytes."""
    return f"{safe_stem(name)}-{digest[:10]}.{EXTENSIONS[kind]}"
