"""Guards against building into (and therefore wiping) the wrong directory.

A full build empties the output directory first. With a careless
``build.output_directory`` such as ``../`` or ``""`` that used to delete the
parent folder, the project itself, or other projects next to it. Every path
that is about to be emptied now goes through :func:`check_output_directory`.

Rules (checked on fully resolved paths, so ``..`` and symlinks cannot dodge
them):

* never the filesystem root, the user's home directory, or any ancestor of
  them;
* never the project root or any directory that contains it;
* never a configured input (content, data, theme, assets, ``.git`` ...), a
  directory containing one, or a directory inside one;
* outside the project only when explicitly forced (``wg build --force``).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path, PureWindowsPath
from typing import Any

from .errors import BuildError

# Inputs that live next to config.yaml in every project layout.
_DEFAULT_PROTECTED = (".git", "themes", "styles", "packages", "config.yaml")


class UnsafeOutputDirectoryError(BuildError):
    """Raised when the output directory would put user files at risk."""


def _resolve(value: Any, base: Path) -> Path:
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve()


def _is_within(path: Path, parent: Path) -> bool:
    return path == parent or path.is_relative_to(parent)


def protected_input_paths(config: Any, project_root: Path) -> list[Path]:
    """Resolved input paths a build must never delete or write into."""
    values: list[Any] = list(_DEFAULT_PROTECTED)
    for key in ("content.source_directory", "content.data_dir", "theme.site_theme_dir"):
        value = config.get(key, None)
        if value:
            values.append(value)
    asset_dirs = config.get("build.asset_dirs", []) or []
    if isinstance(asset_dirs, (list, tuple)):
        values.extend(asset_dirs)
    collections = config.get("content.collections", {}) or {}
    if isinstance(collections, dict):
        for collection_cfg in collections.values():
            if isinstance(collection_cfg, dict) and collection_cfg.get("path"):
                values.append(collection_cfg["path"])
    resolved: list[Path] = []
    for value in values:
        if str(value).strip():
            resolved.append(_resolve(value, project_root))
    return resolved


def check_output_directory(
    output_value: Any,
    *,
    project_root: Path | None = None,
    protected: Iterable[Path] = (),
    allow_outside_project: bool = False,
) -> Path:
    """Validate ``output_value`` and return it resolved, or raise.

    ``allow_outside_project`` is the ``--force`` escape hatch; it never
    permits the root, home, the project itself, or protected inputs.
    """
    raw = "" if output_value is None else str(output_value).strip()
    if not raw:
        raise UnsafeOutputDirectoryError(
            "build.output_directory is empty; set it to a folder such as ./output."
        )

    root = (project_root or Path.cwd()).resolve()
    output = _resolve(raw, root)
    home = Path.home().resolve()

    if output == Path(output.anchor) or _is_within(home, output):
        raise UnsafeOutputDirectoryError(
            f"Refusing to use {output} as the output directory: it is the filesystem "
            "root, your home directory, or one of their parents."
        )
    if _is_within(root, output):
        raise UnsafeOutputDirectoryError(
            f"Refusing to use {output} as the output directory: it is the project "
            f"root ({root}) or contains it, and a build would delete the project."
        )
    for protected_path in protected:
        if _is_within(protected_path, output) or _is_within(output, protected_path):
            raise UnsafeOutputDirectoryError(
                f"Refusing to use {output} as the output directory: it overlaps the "
                f"project input {protected_path}."
            )
    if not _is_within(output, root) and not allow_outside_project:
        raise UnsafeOutputDirectoryError(
            f"The output directory {output} is outside the project ({root}). "
            "A build empties this folder first. If that is really intended, "
            "re-run with --force."
        )
    return output


def check_subdirectory(parent: Path, name: Any, *, label: str = "export_subdir") -> Path:
    """Return ``parent/name`` after making sure it is a real child of ``parent``."""
    raw = "" if name is None else str(name).strip().strip("/\\")
    if not raw:
        raise UnsafeOutputDirectoryError(
            f"{label} is empty; it must name a sub-folder of the output directory."
        )
    parent_resolved = parent.resolve()
    target = (parent_resolved / raw).resolve()
    if target == parent_resolved or not target.is_relative_to(parent_resolved):
        raise UnsafeOutputDirectoryError(
            f"{label} '{raw}' must stay inside the output directory {parent_resolved}."
        )
    return parent / raw


def resolve_safe_relative_path(
    base: Path,
    value: str,
    *,
    label: str = "path",
) -> Path:
    """Resolve a relative path and ensure it stays inside the base directory."""
    raw = str(value).strip()

    if not raw:
        raise UnsafeOutputDirectoryError(f"{label} must not be empty.")

    windows_path = PureWindowsPath(raw)
    normalized = raw.replace("\\", "/")

    if (
        Path(normalized).is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or windows_path.root
        or any(part == ".." for part in normalized.split("/"))
    ):
        raise UnsafeOutputDirectoryError(
            f"{label} must be a safe relative path: {value!r}"
        )

    base_path = base.resolve()
    candidate = (base_path / normalized).resolve()

    if not candidate.is_relative_to(base_path):
        raise UnsafeOutputDirectoryError(
            f"{label} must stay inside {base_path}: {value!r}"
        )

    return candidate
