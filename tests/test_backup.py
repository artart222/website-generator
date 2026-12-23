"""Tests for ``wg backup`` portable archive creation."""

from __future__ import annotations

import json
import tarfile
from pathlib import Path

import pytest
from core.backup import create_backup, is_excluded_path
from core.output_guard import UnsafeOutputDirectoryError

from cli import bootstrap, main
from tests.site_factory import make_site


def _make_backup_site(tmp_path: Path) -> Path:
    return make_site(
        tmp_path / "site",
        {
            "theme": {
                "name": "minimal-blog",
                "settings": "./theme.settings.yaml",
                "site_theme_dir": "./site-theme",
            },
            "build": {
                "output_directory": "./output",
                "asset_dirs": ["./source/assets"],
            },
        },
        files={
            "theme.settings.yaml": 'colors:\n  accent: "#c05621"\n',
            "source/assets/logo.svg": "<svg></svg>\n",
            "source/data/menu.json": "[]\n",
            "site-theme/templates/custom.html": "<p>custom</p>\n",
            # Secrets & non-portable artifacts that MUST be excluded:
            ".env": "SECRET_KEY=top-secret\n",
            "source/.env": "DB_PASSWORD=nope\n",
            "source/.env.local": "API_TOKEN=nope\n",
            "source/assets/server.key": "PRIVATE KEY",
            "source/assets/cert.pem": "CERT",
            "source/assets/site.crt": "CRT",
            "source/data/secrets.yaml": "token: nope\n",
            "source/data/credentials.json": "{}\n",
            "source/__pycache__/mod.cpython-314.pyc": "bytecode",
            "source/.git/config": "[core]\n",
            "source/.venv/bin/python": "bin",
            "output/index.html": "<html>built</html>",
            "backups/old.tar.gz": "old",
        },
    )


def _members(archive: Path) -> set[str]:
    with tarfile.open(archive, "r:gz") as tar:
        return set(tar.getnames())


@pytest.mark.parametrize(
    "rel",
    [
        ".env",
        ".env.local",
        "source/.env.production",
        "keys/private.key",
        "certs/fullchain.pem",
        "certs/site.crt",
        "data/secrets.yaml",
        "data/credentials.json",
        ".git/HEAD",
        ".venv/lib/site.py",
        "pkg/__pycache__/x.pyc",
        "backups/old.tar.gz",
    ],
)
def test_is_excluded_path_rejects_secrets_and_artifacts(rel):
    assert is_excluded_path(Path(rel))


def test_backup_includes_site_files_and_excludes_secrets_and_output(tmp_path):
    root = _make_backup_site(tmp_path)
    cfg_path = root / "config.yaml"
    config = bootstrap(cfg_path)
    result = create_backup(config, config_path=cfg_path)
    assert result.archive.is_file()
    assert result.archive.is_relative_to(root / "backups")

    names = _members(result.archive)
    assert "config.yaml" in names
    assert "theme.settings.yaml" in names
    assert "source/assets/logo.svg" in names
    assert "source/data/menu.json" in names
    assert "site-theme/templates/custom.html" in names
    assert any(n.startswith("source/blog/") for n in names)

    forbidden = {
        ".env",
        "source/.env",
        "source/.env.local",
        "source/assets/server.key",
        "source/assets/cert.pem",
        "source/assets/site.crt",
        "source/data/secrets.yaml",
        "source/data/credentials.json",
        "source/__pycache__/mod.cpython-314.pyc",
        "source/.git/config",
        "source/.venv/bin/python",
        "output/index.html",
        "backups/old.tar.gz",
    }
    assert names.isdisjoint(forbidden)


def test_backup_skips_symlink_pointing_to_secret_or_outside(tmp_path):
    root = _make_backup_site(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("outside", encoding="utf-8")
    (root / "source/assets/link-outside.txt").symlink_to(outside)
    (root / "source/assets/link-secret.txt").symlink_to(root / ".env")
    config = bootstrap(root / "config.yaml")
    result = create_backup(config, config_path=root / "config.yaml")
    names = _members(result.archive)
    assert "source/assets/link-outside.txt" not in names
    assert "source/assets/link-secret.txt" not in names


def test_backup_outside_project_requires_force(tmp_path):
    root = _make_backup_site(tmp_path)
    outside_archive = tmp_path / "elsewhere" / "site.tar.gz"
    config = bootstrap(root / "config.yaml")
    with pytest.raises(UnsafeOutputDirectoryError, match="--force"):
        create_backup(config, config_path=root / "config.yaml", output=outside_archive)
    assert not outside_archive.exists()

    result = create_backup(
        config,
        config_path=root / "config.yaml",
        output=outside_archive,
        allow_outside_project=True,
    )
    assert result.archive == outside_archive.resolve()
    assert outside_archive.is_file()


def test_cli_backup_json_and_force_guard(tmp_path, capsys, monkeypatch):
    root = _make_backup_site(tmp_path)
    outside = tmp_path / "outside.tar.gz"
    monkeypatch.chdir(root)

    assert (
        main(["backup", "--config", str(root / "config.yaml"), "--output", str(outside)])
        == 1
    )
    assert not outside.exists()

    assert (
        main([
            "backup",
            "--config",
            str(root / "config.yaml"),
            "--output",
            str(outside),
            "--force",
            "--json",
        ])
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert Path(payload["archive"]) == outside.resolve()
    assert payload["file_count"] > 0
    assert "config.yaml" in payload["files"]
    assert "source/.env.local" not in payload["files"]


def test_backup_into_existing_directory_creates_timestamped_archive(tmp_path):
    root = _make_backup_site(tmp_path)
    target_dir = root / "exports"
    target_dir.mkdir()
    config = bootstrap(root / "config.yaml")
    result = create_backup(config, config_path=root / "config.yaml", output=target_dir)
    assert result.archive.parent == target_dir.resolve()
    assert result.archive.name.startswith("wg-backup-")
    assert result.archive.name.endswith(".tar.gz")
