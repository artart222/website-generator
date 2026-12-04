"""Validation and safe names for ``MediaAsset.media_file`` (see :mod:`wg_contracts.media`)."""

from __future__ import annotations

import hashlib
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from wg_contracts import media

MESSAGES = {
    "empty": _("The file is empty."),
    "size": _("The file is too large."),
    "type": _("Upload a JPEG, PNG, GIF, WebP or AVIF image."),
    "mismatch": _("The file name does not match the image type."),
}


def _read(file: Any) -> tuple[bytes, int, str]:
    position = file.tell() if hasattr(file, "tell") else 0
    file.seek(0)
    digest = hashlib.sha256()
    head = b""
    size = 0
    for chunk in file.chunks() if hasattr(file, "chunks") else iter(lambda: file.read(65536), b""):
        if not head:
            head = chunk[: media.HEAD_BYTES]
        size += len(chunk)
        digest.update(chunk)
    file.seek(position)
    return head, size, digest.hexdigest()


def validate_image_file(file: Any) -> None:
    """Django validator: a real image of an accepted type within the size limit."""
    head, size, _digest = _read(file)
    try:
        media.check(str(getattr(file, "name", "")), size, head)
    except media.MediaError as exc:
        raise ValidationError(MESSAGES[exc.code], code=f"media_{exc.code}") from exc


def media_upload_to(instance: Any, filename: str) -> str:
    """``runtime-media/<safe stem>-<hash>.<ext>``; the type comes from the bytes."""
    file = getattr(instance, "media_file", None)
    kind, digest = "", ""
    if file is not None and hasattr(file, "seek"):
        head, _size, digest = _read(file)
        kind = media.sniff(head) or ""
    if not kind:
        return f"runtime-media/{media.safe_stem(filename)}"
    return f"runtime-media/{media.stored_name(filename, kind, digest)}"
