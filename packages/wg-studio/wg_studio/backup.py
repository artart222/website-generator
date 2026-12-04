"""Backups: one zip with the site folder and the database (Phase 3.8).

``site/``          the site tree, without the build output, Git data,
                   virtual environments, ``.env`` files, caches and the
                   studio's own data folder
``database.json``  ``dumpdata`` of the studio (and runtime) database:
                   users, products, orders, runs, ...
``manifest.json``  when and from what the backup was made
``RESTORE.txt``    where the restore steps are documented

Restore: see docs/en/studio.md ("Backup and restore").
"""

from __future__ import annotations

import datetime as dt
import fnmatch
import io
import json
import os
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

from django.conf import settings
from django.core.management import call_command

from . import __version__
from .site import studio_data_dir
from .sitefiles import SiteInfo

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "python_env", "node_modules", "__pycache__",
    ".mypy_cache", ".ruff_cache", ".pytest_cache", ".wg-studio", ".wg-cache", "secrets",
}
SKIP_FILES = [".env", ".env.*", "*.pyc", "*.sqlite3", "*.sqlite3-journal", "*.key", "*.pem"]
DUMP_EXCLUDE = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]

RESTORE_TEXT = """Website Generator backup

1. Unzip this file.
2. Copy the site/ folder to where the site should live.
3. Point the studio at it (WG_STUDIO_SITE_DIR), create an empty database
   and run:  python -m wg_studio.manage migrate
4. Load the data:  python -m wg_studio.manage loaddata database.json
5. Build and publish from the studio.

Full steps: docs/en/studio.md, "Backup and restore" (Persian: docs/fa/studio.md).
"""


def _output_dir(site: SiteInfo) -> Path | None:
    build = site.data.get("build") if isinstance(site.data.get("build"), dict) else {}
    raw = (build or {}).get("output_directory") or site.data.get("output_directory") or "./output"
    path = (site.root / str(raw)).resolve()
    return path


def site_files(site: SiteInfo) -> Iterator[tuple[Path, str]]:
    """``(file, name in the zip)`` for every file worth keeping, symlinks skipped."""
    root = site.root.resolve()
    skip = {p for p in (_output_dir(site), studio_data_dir().resolve()) if p is not None}
    for current, dirs, files in os.walk(root, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(
            d for d in dirs
            if d not in SKIP_DIRS and (here / d).resolve() not in skip and not (here / d).is_symlink()
        )
        for name in sorted(files):
            path = here / name
            if path.is_symlink() or any(fnmatch.fnmatch(name, pattern) for pattern in SKIP_FILES):
                continue
            yield path, "site/" + path.relative_to(root).as_posix()


def dump_excludes() -> list[str]:
    """``DUMP_EXCLUDE`` limited to installed apps (the standalone studio has no admin)."""
    from django.apps import apps

    labels = {config.label for config in apps.get_app_configs()}
    return [label for label in DUMP_EXCLUDE if label.split(".")[0] in labels]


def dump_database() -> str:
    buffer = io.StringIO()
    call_command(
        "dumpdata", exclude=dump_excludes(), natural_foreign=True, natural_primary=True, indent=1, stdout=buffer
    )
    return buffer.getvalue()


def write_backup(site: SiteInfo, target: IO[bytes]) -> dict[str, Any]:
    """Write the backup zip to ``target``; returns the manifest."""
    files = 0
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, name in site_files(site):
            archive.write(path, name)
            files += 1
        database = dump_database()
        archive.writestr("database.json", database)
        manifest = {
            "format": 1,
            "created_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "wg_studio": __version__,
            "site_name": site.name,
            "site_files": files,
            "database_engine": settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1],
            "excluded": sorted(SKIP_DIRS) + SKIP_FILES + ["<build output>", "<studio data folder>"],
        }
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
        archive.writestr("RESTORE.txt", RESTORE_TEXT)
    return manifest


def file_name(site: SiteInfo) -> str:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    slug = "".join(ch if ch.isascii() and (ch.isalnum() or ch in "-_") else "-" for ch in site.root.name).strip("-")
    return f"{slug or 'site'}-backup-{stamp}.zip"
