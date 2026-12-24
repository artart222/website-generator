"""``wg backup``: bundle a portable, secret-free archive of a site project."""

from __future__ import annotations

import os
import tarfile
import tempfile
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from .output_guard import UnsafeOutputDirectoryError, _is_within, _resolve

DEFAULT_BACKUP_DIR = "backups"

_EXCLUDED_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    ".env",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".cache",
    ".wg-cache",
    "node_modules",
    "dist",
    "build",
    DEFAULT_BACKUP_DIR,
})

_EXCLUDED_FILENAMES = frozenset({
    ".env",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".ds_store",
    "thumbs.db",
    "id_rsa",
    "id_ed25519",
    "id_ecdsa",
    "id_dsa",
    "credentials.json",
    "secrets.yaml",
    "secrets.yml",
    "secrets.json",
})

_EXCLUDED_SUFFIXES = (
    ".pem",
    ".key",
    ".crt",
    ".cer",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".secret",
    ".secrets",
    ".pyc",
    ".pyo",
)


@dataclass(frozen=True)
class BackupResult:
    archive: Path
    files: list[str]
    skipped: list[str]


@dataclass(frozen=True)
class BackupVerificationResult:
    archive: Path
    ok: bool
    file_count: int
    issues: list[str]


def default_archive_name() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"wg-backup-{stamp}.tar.gz"


def is_excluded_path(rel_path: Path) -> bool:
    """Return True when ``rel_path`` is a secret, cache, VCS, or build artifact."""
    for part in rel_path.parts:
        if part.lower() in _EXCLUDED_DIRS:
            return True
    name = rel_path.name.lower()
    if name in _EXCLUDED_FILENAMES or name.startswith(".env."):
        return True
    return name.endswith(_EXCLUDED_SUFFIXES)


def check_backup_destination(
    output_value: str | Path | None,
    *,
    project_root: Path,
    allow_outside_project: bool = False,
) -> Path:
    """Resolve and guard the backup archive destination.

    Writing outside ``project_root`` requires ``allow_outside_project=True``
    (``wg backup --force``). The filesystem root and user home directory are
    never allowed as archive destinations.
    """
    root = project_root.resolve()
    if output_value is None or not str(output_value).strip():
        target = (root / DEFAULT_BACKUP_DIR / default_archive_name()).resolve()
    else:
        target = _resolve(output_value, root)
        if target.exists() and target.is_dir():
            target = (target / default_archive_name()).resolve()

    home = Path.home().resolve()
    if target == Path(target.anchor) or target == home:
        raise UnsafeOutputDirectoryError(
            f"Refusing to write backup archive to {target}: choose a file path."
        )
    if not _is_within(target, root) and not allow_outside_project:
        raise UnsafeOutputDirectoryError(
            f"The backup destination {target} is outside the project ({root}). "
            "If that is really intended, re-run with --force."
        )
    return target


def _candidate_inputs(config: Any, project_root: Path, config_path: Path) -> list[Path]:
    raw: list[Any] = [
        config_path,
        config.get("theme.settings", "theme.settings.yaml"),
        config.get("content.source_directory", ""),
        config.get("content.data_dir", ""),
        config.get("theme.site_theme_dir", ""),
        "theme.settings.yaml",
        "styles",
        "assets",
        "locales",
    ]
    asset_dirs = config.get("build.asset_dirs", []) or []
    if isinstance(asset_dirs, (list, tuple)):
        raw.extend(asset_dirs)
    collections = config.get("content.collections", {}) or {}
    if isinstance(collections, dict):
        for cfg in collections.values():
            if isinstance(cfg, dict) and cfg.get("path"):
                raw.append(cfg["path"])

    paths: list[Path] = []
    for entry in raw:
        if not entry or not str(entry).strip():
            continue
        path = Path(str(entry)).expanduser()
        if not path.is_absolute():
            path = project_root / path
        if path.exists():
            paths.append(path)
    return paths


def collect_backup_files(
    config: Any,
    *,
    project_root: Path,
    config_path: Path,
    archive_path: Path | None = None,
) -> tuple[list[tuple[Path, str]], list[str]]:
    """Return ``(included[(src, arcname)], skipped_labels)`` for a project backup."""
    root = project_root.resolve()
    raw_output = config.get("build.output_directory", config.get("output_directory", ""))
    output_dir = _resolve(raw_output, root) if raw_output and str(raw_output).strip() else None
    resolved_archive = archive_path.resolve() if archive_path is not None else None

    included: dict[str, Path] = {}
    skipped: list[str] = []
    seen_skipped: set[str] = set()

    def skip(label: str) -> None:
        if label not in seen_skipped:
            seen_skipped.add(label)
            skipped.append(label)

    def consider_file(path: Path) -> None:
        try:
            rel = path.absolute().relative_to(root)
        except ValueError:
            return
        label = rel.as_posix()
        if path.is_symlink():
            target = path.resolve()
            if not _is_within(target, root):
                skip(label)
                return
            target_rel = target.relative_to(root)
            if is_excluded_path(target_rel):
                skip(label)
                return
            resolved = target
        else:
            resolved = path.resolve()
        if output_dir is not None and _is_within(resolved, output_dir):
            skip(label)
            return
        if resolved_archive is not None and resolved == resolved_archive:
            skip(label)
            return
        if is_excluded_path(rel):
            skip(label)
            return
        included.setdefault(label, resolved)

    for candidate in _candidate_inputs(config, root, config_path):
        if candidate.is_file() or candidate.is_symlink():
            consider_file(candidate)
            continue
        if not candidate.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(candidate, followlinks=False):
            current = Path(dirpath)
            try:
                rel_dir = current.absolute().relative_to(root)
            except ValueError:
                dirnames[:] = []
                continue
            if output_dir is not None and _is_within(current.resolve(), output_dir):
                skip(rel_dir.as_posix())
                dirnames[:] = []
                continue
            pruned: list[str] = []
            for dname in sorted(dirnames):
                child = current / dname
                rel_child = child.absolute().relative_to(root)
                if is_excluded_path(rel_child) or (
                    output_dir is not None and _is_within(child.resolve(), output_dir)
                ):
                    skip(rel_child.as_posix())
                    continue
                pruned.append(dname)
            dirnames[:] = pruned
            for fname in sorted(filenames):
                consider_file(current / fname)

    entries = [(included[arc], arc) for arc in sorted(included)]
    return entries, sorted(skipped)


def create_backup(
    config: Any,
    *,
    config_path: str | Path,
    output: str | Path | None = None,
    allow_outside_project: bool = False,
) -> BackupResult:
    """Create a portable ``.tar.gz`` backup containing no secrets or build artifacts."""
    cfg_path = Path(config_path).resolve()
    project_root = cfg_path.parent
    archive = check_backup_destination(
        output,
        project_root=project_root,
        allow_outside_project=allow_outside_project,
    )
    entries, skipped = collect_backup_files(
        config,
        project_root=project_root,
        config_path=cfg_path,
        archive_path=archive,
    )
    archive.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".wg-backup-", suffix=".tar.gz", dir=archive.parent)
    tmp_path = Path(tmp_name)
    try:
        os.close(fd)
        with tarfile.open(tmp_path, "w:gz") as tar:
            for src, arcname in entries:
                tar.add(src, arcname=arcname, recursive=False)
        os.replace(tmp_path, archive)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    return BackupResult(
        archive=archive,
        files=[arcname for _, arcname in entries],
        skipped=skipped,
    )


def _check_member_safety(member: tarfile.TarInfo) -> tuple[str, list[str]]:
    raw_name = member.name
    issues: list[str] = []
    if not raw_name or "\x00" in raw_name:
        return raw_name, [f"Invalid archive member name: {raw_name!r}"]
    normalized = raw_name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        issues.append(f"Absolute path in archive: {raw_name}")
    parts = PurePosixPath(normalized).parts
    if ".." in parts:
        issues.append(f"Path traversal member in archive: {raw_name}")
    if member.issym() or member.islnk():
        issues.append(f"Unsafe link member in archive: {raw_name} -> {member.linkname}")
    elif not (member.isreg() or member.isdir()):
        issues.append(f"Unsupported special member in archive: {raw_name}")
    rel_name = normalized.strip("/")
    if (
        rel_name
        and ".." not in parts
        and not normalized.startswith("/")
        and is_excluded_path(Path(rel_name))
    ):
        issues.append(f"Excluded or sensitive file in archive: {raw_name}")
    return normalized.rstrip("/"), issues


def verify_backup(
    archive_path: str | Path,
    *,
    expected_config_name: str | None = None,
) -> BackupVerificationResult:
    """Verify that a ``wg backup`` archive is intact, safe, and secret-free."""
    archive = Path(archive_path).expanduser().resolve()
    if not archive.exists():
        return BackupVerificationResult(
            archive=archive,
            ok=False,
            file_count=0,
            issues=[f"Archive does not exist: {archive}"],
        )
    if not archive.is_file():
        return BackupVerificationResult(
            archive=archive,
            ok=False,
            file_count=0,
            issues=[f"Archive path is not a file: {archive}"],
        )

    issues: list[str] = []
    seen_names: set[str] = set()
    regular_files: list[str] = []
    try:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                norm_name, member_issues = _check_member_safety(member)
                issues.extend(member_issues)
                if norm_name in seen_names:
                    issues.append(f"Duplicate member in archive: {member.name}")
                else:
                    seen_names.add(norm_name)
                if member.isreg():
                    regular_files.append(norm_name)
                    fh = tar.extractfile(member)
                    if fh is not None:
                        with fh:
                            while fh.read(65536):
                                pass
    except (tarfile.TarError, OSError, EOFError, zlib.error) as exc:
        issues.append(f"Corrupt or unreadable gzipped tar archive: {exc}")
        return BackupVerificationResult(
            archive=archive,
            ok=False,
            file_count=len(regular_files),
            issues=issues,
        )

    if not regular_files:
        issues.append("Archive contains no files.")
    else:
        file_set = set(regular_files)
        if expected_config_name:
            if expected_config_name not in file_set:
                issues.append(
                    f"Missing site configuration in archive: {expected_config_name}"
                )
        elif not ({"config.yaml", "config.yml"} & file_set):
            issues.append(
                "Missing site configuration (config.yaml or config.yml) in archive."
            )

    return BackupVerificationResult(
        archive=archive,
        ok=not issues,
        file_count=len(regular_files),
        issues=issues,
    )
