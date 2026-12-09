"""The build must never empty a directory that holds user files (item 0.4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from core.config import Config
from core.frontend_manager import build_custom_framework_target
from core.output_guard import (
    UnsafeOutputDirectoryError,
    check_output_directory,
    check_subdirectory,
    protected_input_paths,
    resolve_safe_relative_path,
)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "site"
    (root / "source").mkdir(parents=True)
    (root / "source" / "index.md").write_text("# hi", encoding="utf-8")
    (tmp_path / "PRECIOUS_DO_NOT_DELETE.txt").write_text("keep", encoding="utf-8")
    return root


@pytest.mark.parametrize("value", ["", "   ", None])
def test_empty_output_directory_is_rejected(project, value):
    with pytest.raises(UnsafeOutputDirectoryError, match="empty"):
        check_output_directory(value, project_root=project)


@pytest.mark.parametrize("value", [".", "./", "..", "../..", "/"])
def test_project_root_parents_and_filesystem_root_are_rejected(project, value):
    with pytest.raises(UnsafeOutputDirectoryError):
        check_output_directory(value, project_root=project, allow_outside_project=True)


def test_home_directory_is_rejected_even_with_force(project):
    with pytest.raises(UnsafeOutputDirectoryError, match="home"):
        check_output_directory(Path.home(), project_root=project, allow_outside_project=True)


def test_sibling_folder_requires_force(project):
    with pytest.raises(UnsafeOutputDirectoryError, match="--force"):
        check_output_directory("../public", project_root=project)
    resolved = check_output_directory(
        "../public", project_root=project, allow_outside_project=True
    )
    assert resolved == (project.parent / "public").resolve()


def test_output_inside_project_is_allowed(project):
    assert check_output_directory("./output", project_root=project) == (
        project / "output"
    ).resolve()


@pytest.mark.parametrize("value", ["./source", "./source/out", "./themes"])
def test_output_overlapping_inputs_is_rejected(project, value):
    config = Config()
    config.settings["content"]["source_directory"] = "./source"
    protected = protected_input_paths(config, project)
    with pytest.raises(UnsafeOutputDirectoryError, match="overlaps"):
        check_output_directory(
            value, project_root=project, protected=protected, allow_outside_project=True
        )


def test_build_refuses_to_wipe_parent_directory(project, monkeypatch):
    """Regression: output_directory '../' used to delete the parent folder."""
    from core.project import Project

    monkeypatch.chdir(project)
    config = Config()
    config.settings["site"]["navigation"] = []
    config.settings["content"]["source_directory"] = "./source"
    config.settings["build"]["output_directory"] = "../"
    with pytest.raises(UnsafeOutputDirectoryError):
        Project(config, allow_output_outside_project=True).build()
    assert (project.parent / "PRECIOUS_DO_NOT_DELETE.txt").exists()
    assert (project / "source" / "index.md").exists()


@pytest.mark.parametrize("name", ["", "/", "..", "../escape", "a/../.."])
def test_frontend_export_subdir_must_stay_inside_output(tmp_path, name):
    with pytest.raises(UnsafeOutputDirectoryError):
        check_subdirectory(tmp_path, name)


def test_custom_framework_target_without_source_dir_copies_nothing(tmp_path, monkeypatch):
    """Regression: Path('') is truthy and used to copy the whole CWD."""
    import logging

    workdir = tmp_path / "project"
    workdir.mkdir()
    (workdir / "secret.txt").write_text("x", encoding="utf-8")
    output_dir = workdir / "output"
    output_dir.mkdir()
    monkeypatch.chdir(workdir)

    class _FS:
        def copy_directory(self, *args, **kwargs):  # pragma: no cover - must not run
            raise AssertionError("nothing should be copied")

    result = build_custom_framework_target(
        target={"name": "custom"},
        config=Config(),
        fs_manager=_FS(),
        output_dir=output_dir,
        logger=logging.getLogger("test"),
        runtime_public_config={},
    )
    assert result["output_subdir"] == "custom"
    assert not (output_dir / "custom").exists()


# Tests for safe relative path validation.

def test_safe_relative_path_is_allowed(tmp_path):
    result = resolve_safe_relative_path(
        tmp_path,
        "content/posts.json",
        label="test.path",
    )
    assert result == (tmp_path / "content" / "posts.json").resolve()


@pytest.mark.parametrize(
    "value",
    [
        "../secret.json",
        "content/../../secret.json",
        "/etc/passwd",
        "C:\\Windows\\secret.txt",
        "\\\\server\\share\\secret.txt",
    ],
)
def test_unsafe_relative_paths_are_rejected(tmp_path, value):
    with pytest.raises(UnsafeOutputDirectoryError):
        resolve_safe_relative_path(
            tmp_path,
            value,
            label="test.path",
        )
