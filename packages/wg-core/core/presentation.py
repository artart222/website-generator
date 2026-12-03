"""Presentation helpers (view-model concerns kept out of the domain entity).

Choosing a safe share image is a presentation decision, not a property of
the ``Page`` domain entity. Price display lives in the optional
``wg-commerce`` package (:mod:`wg_commerce.presentation`).
"""

from __future__ import annotations

from typing import Any

DEFAULT_SHARE_IMAGE = "/assets/default-share.png"


def safe_image_url(image_value: Any) -> str:
    """Return a usable share-image URL, falling back to a default."""
    if isinstance(image_value, list):
        return str(image_value[0]) if image_value else DEFAULT_SHARE_IMAGE
    if isinstance(image_value, str) and image_value:
        return image_value
    return DEFAULT_SHARE_IMAGE
