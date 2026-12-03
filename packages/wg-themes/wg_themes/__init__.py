"""The themes bundled with website-generator, shipped as package data.

wg-core looks themes up in a project's own ``themes/`` folder first and
then in every folder registered under the ``wg.themes`` entry-point group;
this package registers :func:`themes_root`.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["available_themes", "theme_path", "themes_root"]

_ROOT = Path(__file__).resolve().parent / "themes"


def themes_root() -> Path:
    """The folder that holds one sub-folder per bundled theme."""
    return _ROOT


def available_themes() -> list[str]:
    """Names of the bundled themes (folders with a ``theme.yaml``)."""
    return sorted(p.name for p in _ROOT.iterdir() if (p / "theme.yaml").is_file())


def theme_path(name: str) -> Path | None:
    """The folder of a bundled theme, or ``None`` when there is no such theme."""
    candidate = _ROOT / name
    return candidate if (candidate / "theme.yaml").is_file() else None
