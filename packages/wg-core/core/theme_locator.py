"""Find a theme by name: the project's ``themes/`` folder, then installed themes.

Installed themes come from the ``wg.themes`` entry-point group: each entry
point is a callable that returns a folder with one sub-folder per theme.
``wg-themes`` registers the bundled themes this way, so a pip-installed
``wg build`` finds ``minimal-blog`` without a ``themes/`` folder.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from functools import lru_cache
from importlib.metadata import entry_points
from pathlib import Path

logger = logging.getLogger(__name__)

ENTRY_POINT_GROUP = "wg.themes"


def is_theme_dir(path: Path) -> bool:
    """A theme folder has a ``theme.yaml`` (or, for legacy themes, ``layouts/``)."""
    return (path / "theme.yaml").is_file() or (path / "layouts").is_dir()


def _load_roots(loaders: Iterable[tuple[str, Callable[[], object]]]) -> tuple[Path, ...]:
    roots: list[Path] = []
    for name, load in loaders:
        try:
            provider = load()
            root = Path(provider() if callable(provider) else provider)  # type: ignore[arg-type]
        except Exception:
            logger.warning("Could not load the theme entry point '%s'.", name, exc_info=True)
            continue
        if root.is_dir() and root not in roots:
            roots.append(root)
    return tuple(roots)


@lru_cache(maxsize=1)
def installed_theme_roots() -> tuple[Path, ...]:
    """Folders of installed themes, in entry-point order (cached per process)."""
    found = [(ep.name, ep.load) for ep in entry_points(group=ENTRY_POINT_GROUP)]
    roots = _load_roots(found)
    if roots:
        return roots
    # Without entry-point metadata (e.g. running from a bare source tree),
    # fall back to importing the bundled package directly.
    try:
        import wg_themes
    except ImportError:
        return ()
    return _load_roots([("wg_themes", lambda: wg_themes.themes_root)])


def find_theme(
    name: str,
    project_root: Path | None = None,
    *,
    roots: Iterable[Path] | None = None,
) -> Path | None:
    """The folder of theme ``name``, or ``None`` when no theme has that name.

    ``project_root/themes/<name>`` wins over installed themes, so a project
    can replace a bundled theme by keeping a copy of its own.
    """
    candidates: list[Path] = []
    if project_root is not None:
        candidates.append(Path(project_root) / "themes" / name)
    for root in installed_theme_roots() if roots is None else roots:
        candidates.append(Path(root) / name)
    for candidate in candidates:
        if is_theme_dir(candidate):
            return candidate
    return None


def available_themes(project_root: Path | None = None) -> list[str]:
    """Names of every theme the project can use (its own and installed ones)."""
    names: set[str] = set()
    folders = [Path(project_root) / "themes"] if project_root is not None else []
    folders += list(installed_theme_roots())
    for folder in folders:
        if folder.is_dir():
            names.update(p.name for p in folder.iterdir() if is_theme_dir(p))
    return sorted(names)


def eject_theme_file(theme_dir: Path, site_theme_dir: Path, target: str) -> Path:
    """Copy one theme file into ``site-theme/`` so the site can override it.

    Used by ``wg theme eject`` and the studio. Refuses paths outside the
    theme and never replaces an existing override.
    """
    import shutil
    from pathlib import PurePosixPath

    pure = PurePosixPath(str(target).replace("\\", "/"))
    if not str(target) or pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"Not a theme file path: {target}")
    source = Path(theme_dir) / pure
    destination = Path(site_theme_dir) / pure
    if not source.is_file():
        raise FileNotFoundError(f"Theme file not found: {source}")
    if destination.exists():
        raise FileExistsError(
            f"Theme override already exists: {destination}. Remove it first if you want to replace it."
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return destination
