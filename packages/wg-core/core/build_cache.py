"""Incremental build cache.

Skips re-rendering pages whose inputs have not changed since the last build
and removes output files that the current build no longer produces.

*Build signature* - when any of these change, every page is re-rendered:
the whole configuration, theme tokens and settings, every template and
translation file in the template directories (theme, site-theme, extra and
extension template dirs), the core and project translation catalogs, site
data files, and the wg version.

*Page hash* - per page: raw content, rendered Markdown, metadata, model
data, layout, URL, pagination and tag links, plus a site fingerprint
(navigation, header, and every page's URL/title/date/summary/tags). Editing
the body of one post re-renders that post only; adding, removing or
renaming a page re-renders every page, because listings and navigation may
show it.

*Orphans* - the manifest records every HTML page and ``data/`` JSON file the
build wrote. Files from the previous build that are not produced again
(a deleted post, a renamed slug) are deleted, and empty folders pruned.

This is opt-in (``build.incremental``); the default full build empties the
output folder instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MANIFEST_FILENAME = ".wg-build-cache.json"
MANIFEST_VERSION = 2
TEMPLATE_SUFFIXES = (".html", ".htm", ".txt", ".xml", ".json", ".yaml", ".yml")


def _digest(value: Any) -> str:
    blob = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def compute_build_signature(parts: dict[str, Any]) -> str:
    """Hash the global inputs that, when changed, invalidate every page."""
    return _digest(parts)


def hash_files(paths: Iterable[Path | str], suffixes: tuple[str, ...] | None = None) -> str:
    """Hash the names and bytes of every file under ``paths`` (files or folders)."""
    digest = hashlib.sha256()
    for root in sorted({Path(p) for p in paths}, key=str):
        if root.is_file():
            files = [root]
        elif root.is_dir():
            files = sorted(p for p in root.rglob("*") if p.is_file())
        else:
            continue
        for path in files:
            if suffixes and path.suffix.lower() not in suffixes:
                continue
            if any(part.startswith(".") or part == "__pycache__" for part in path.parts):
                continue
            digest.update(str(path).encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


class BuildCache:
    """Reads/writes the incremental build manifest in the output folder."""

    def __init__(self, output_dir: Path, build_signature: str) -> None:
        self.output_dir = Path(output_dir)
        self.manifest_path = self.output_dir / MANIFEST_FILENAME
        self.build_signature = build_signature
        self._previous: dict[str, str] = {}
        self._current: dict[str, str] = {}
        self._previous_outputs: set[str] = set()
        self._current_outputs: set[str] = set()

    # -- manifest ------------------------------------------------------------

    def load(self) -> None:
        """Read the previous manifest and start recording a new build."""
        self._previous = {}
        self._previous_outputs = set()
        self._current = {}
        self._current_outputs = set()
        if not self.manifest_path.exists():
            return
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        outputs = data.get("outputs", [])
        if isinstance(outputs, list):
            # Kept even when the signature changed: orphans must still go.
            self._previous_outputs = {str(item) for item in outputs}
        if data.get("signature") != self.build_signature:
            return
        entries = data.get("pages", {})
        self._previous = entries if isinstance(entries, dict) else {}

    def save(self) -> None:
        manifest = {
            "version": MANIFEST_VERSION,
            "signature": self.build_signature,
            "pages": self._current,
            "outputs": sorted(self._current_outputs),
        }
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(
            json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # -- pages ---------------------------------------------------------------

    def page_hash(
        self,
        *,
        raw_content: str,
        metadata: dict[str, Any],
        layout: str | None,
        extra: dict[str, Any] | None = None,
    ) -> str:
        return _digest(
            {"raw": raw_content, "metadata": metadata, "layout": layout, "extra": extra or {}}
        )

    def is_unchanged(self, key: str, page_hash: str) -> bool:
        return self._previous.get(key) == page_hash

    def record(self, key: str, page_hash: str) -> None:
        self._current[key] = page_hash

    # -- outputs and orphans -------------------------------------------------

    def _relative(self, path: Path | str) -> str | None:
        try:
            return Path(path).resolve().relative_to(self.output_dir.resolve()).as_posix()
        except (OSError, ValueError):
            return None

    def record_output(self, path: Path | str) -> None:
        relative = self._relative(path)
        if relative is not None:
            self._current_outputs.add(relative)

    def remove_orphans(self) -> list[Path]:
        """Delete files the previous build wrote that this build did not."""
        removed: list[Path] = []
        root = self.output_dir.resolve()
        for relative in sorted(self._previous_outputs - self._current_outputs):
            target = (root / relative).resolve()
            if target == root or root not in target.parents:
                continue  # never touch anything outside the output folder
            if target.is_file() or target.is_symlink():
                target.unlink()
                removed.append(target)
                self._prune_empty_parents(target.parent, root)
        for path in removed:
            logger.info("Removed stale output %s", path)
        return removed

    @staticmethod
    def _prune_empty_parents(folder: Path, root: Path) -> None:
        while folder != root and root in folder.parents:
            try:
                folder.rmdir()
            except OSError:
                return
            folder = folder.parent
