"""Shared accessibility rules for the build-time warning and ``wg check``.

Both checks ask the same question about every ``<img>``: does it need an alt
warning? Keeping the rule in one place means authors never get a warning from
``wg build`` that ``wg check`` does not report, or the other way round. Each
caller keeps its own reporting (the source path and line at build time, the
built HTML file, line and column for ``wg check``).
"""

from __future__ import annotations

from collections.abc import Iterable

# Roles that mark an image as decorative, so it needs no alternative text.
DECORATIVE_ROLES = frozenset({"presentation", "none"})


def image_needs_alt_warning(attrs: Iterable[tuple[str, str | None]]) -> bool:
    """Return ``True`` when an ``<img>`` has no ``alt`` attribute.

    The rule follows the usual HTML convention:

    * no ``alt`` attribute: warning;
    * ``alt=""`` (or any other value): the author decided, so stay quiet.
      An empty ``alt`` marks the image as decorative on purpose;
    * ``role="presentation"`` or ``role="none"``: decorative too, stay quiet.
    """
    has_alt = False
    role = ""
    for name, value in attrs:
        lowered = name.lower()
        if lowered == "alt":
            has_alt = True
        elif lowered == "role":
            role = (value or "").strip().lower()
    return not has_alt and role not in DECORATIVE_ROLES
