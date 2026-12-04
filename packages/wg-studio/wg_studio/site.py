"""Where the studio's site lives (no Django imports)."""

from __future__ import annotations

import os
from pathlib import Path


def site_root() -> Path:
    """The site folder the studio works on.

    With several sites (``WG_SITES_FILE``) the active site's folder.
    Otherwise ``WG_STUDIO_SITE_DIR``, else the folder of ``WG_CONFIG_PATH``
    (the runtime's config file), else the current directory.
    """
    from wg_contracts.sites import current_site

    site = current_site()
    if site is not None:
        return Path(site.root)
    return _base_root()


def _base_root() -> Path:
    explicit = os.environ.get("WG_STUDIO_SITE_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser().resolve()
    config_path = os.environ.get("WG_CONFIG_PATH", "").strip()
    if config_path:
        return Path(config_path).expanduser().resolve().parent
    return Path.cwd().resolve()


def config_path() -> Path:
    """The site's ``config.yaml`` (``WG_STUDIO_CONFIG`` names another file in the site)."""
    from wg_contracts.sites import current_site

    site = current_site()
    if site is not None:
        return Path(site.config)
    name = os.environ.get("WG_STUDIO_CONFIG", "").strip() or "config.yaml"
    return site_root() / name


def studio_data_dir() -> Path:
    """Studio state (its SQLite database, build logs): ``WG_STUDIO_DATA_DIR`` or ``<site>/.wg-studio``."""
    explicit = os.environ.get("WG_STUDIO_DATA_DIR", "").strip()
    path = Path(explicit).expanduser() if explicit else _base_root() / ".wg-studio"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def site_data_dir() -> Path:
    """Per-site studio files (trash, backups): the data folder, or
    ``<data>/sites/<key>`` while one of several sites is active.

    The data folder itself (the studio database) is shared, so with several
    sites set ``WG_STUDIO_DATA_DIR``; ``<site>/.wg-studio`` would follow the
    active site.
    """
    from wg_contracts.sites import site_subdir

    path = Path(site_subdir(studio_data_dir()))
    path.mkdir(parents=True, exist_ok=True)
    return path
