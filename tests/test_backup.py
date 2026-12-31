"""Tests for ``wg backup`` portable archive creation."""

from __future__ import annotations

import io
import json
import tarfile
from pathlib import Path

import pytest
from core.backup import create_backup, is_excluded_path, verify_backup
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
    skipped_paths = {
        "source/.env",
        "source/.env.local",
        "source/.git",
        "source/.venv",
        "source/__pycache__",
        "source/assets/server.key",
        "source/assets/cert.pem",
        "source/assets/site.crt",
        "source/data/secrets.yaml",
        "source/data/credentials.json",
    }
    assert payload["skipped_count"] == len(skipped_paths)
    assert payload["skipped_count"] > 0
    # Skipped directories are counted once each, so also reject any file
    # nested under one of them (e.g. source/.git/config), not just the
    # directory paths themselves. Match whole path components so a file
    # such as source/.github/workflow.yml is not treated as inside
    # source/.git.
    for paths in (payload["files"], _members(outside)):
        leaked = {
            path
            for path in paths
            for skipped in skipped_paths
            if path == skipped or path.startswith(skipped + "/")
        }
        assert not leaked


def test_backup_into_existing_directory_creates_timestamped_archive(tmp_path):
    root = _make_backup_site(tmp_path)
    target_dir = root / "exports"
    target_dir.mkdir()
    config = bootstrap(root / "config.yaml")
    result = create_backup(config, config_path=root / "config.yaml", output=target_dir)
    assert result.archive.parent == target_dir.resolve()
    assert result.archive.name.startswith("wg-backup-")
    assert result.archive.name.endswith(".tar.gz")


def _write_tar_gz(path: Path, members: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members:
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_verify_backup_succeeds_on_created_archive_text_and_json(
    tmp_path, capsys, monkeypatch
):
    root = _make_backup_site(tmp_path)
    monkeypatch.chdir(root)
    archive_a = root / "backups" / "a.tar.gz"
    archive_b = root / "backups" / "b.tar.gz"

    assert (
        main([
            "backup",
            "--config",
            str(root / "config.yaml"),
            "--output",
            str(archive_a),
            "--verify",
        ])
        == 0
    )
    out = capsys.readouterr().out
    assert "Created backup:" in out
    assert "Verified backup:" in out

    assert (
        main([
            "backup",
            "--config",
            str(root / "config.yaml"),
            "--output",
            str(archive_b),
            "--verify",
            "--json",
        ])
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["verified"] is True
    assert payload["issues"] == []

    assert main(["backup", "--verify", str(archive_b), "--json"]) == 0
    verify_payload = json.loads(capsys.readouterr().out)
    assert Path(verify_payload["archive"]) == archive_b.resolve()
    assert verify_payload["verified"] is True
    assert verify_payload["file_count"] == payload["file_count"]
    assert verify_payload["issues"] == []


def test_verify_backup_rejects_secret_member(tmp_path):
    archive = _write_tar_gz(
        tmp_path / "with-secret.tar.gz",
        [
            ("config.yaml", b"version: 2\n"),
            (".env", b"SECRET_KEY=leaked\n"),
            ("source/assets/server.key", b"PRIVATE KEY"),
        ],
    )
    report = verify_backup(archive)
    assert report.ok is False
    assert any(".env" in issue for issue in report.issues)
    assert any("server.key" in issue for issue in report.issues)


def test_verify_backup_rejects_path_traversal_absolute_and_symlink(tmp_path):
    archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        cfg = b"version: 2\n"
        info = tarfile.TarInfo("config.yaml")
        info.size = len(cfg)
        tar.addfile(info, io.BytesIO(cfg))

        trav = tarfile.TarInfo("../evil.txt")
        trav.size = 4
        tar.addfile(trav, io.BytesIO(b"evil"))

        abs_info = tarfile.TarInfo("/etc/passwd")
        abs_info.size = 4
        tar.addfile(abs_info, io.BytesIO(b"root"))

        sym = tarfile.TarInfo("source/link")
        sym.type = tarfile.SYMTYPE
        sym.linkname = "/etc/shadow"
        tar.addfile(sym)

    report = verify_backup(archive)
    assert report.ok is False
    assert any("traversal" in i.lower() for i in report.issues)
    assert any("absolute" in i.lower() for i in report.issues)
    assert any("link" in i.lower() for i in report.issues)


@pytest.mark.parametrize(
    "name",
    ["SOURCE/.ENV.PROD", "certs/FULLCHAIN.PEM", "keys/ID_ED25519"],
)
def test_verify_backup_rejects_nested_secrets_in_any_case(tmp_path, name):
    archive = _write_tar_gz(
        tmp_path / "secret.tar.gz", [("config.yaml", b"version: 2\n"), (name, b"x")]
    )
    report = verify_backup(archive)
    assert report.ok is False
    assert report.issues == [f"Excluded or sensitive file in archive: {name}"]


@pytest.mark.parametrize(
    ("name", "issue"),
    [
        ("..\\evil.txt", "Path traversal member in archive: ..\\evil.txt"),
        ("C:\\Windows\\win.ini", "Absolute path in archive: C:\\Windows\\win.ini"),
    ],
)
def test_verify_backup_rejects_windows_style_unsafe_paths(tmp_path, name, issue):
    archive = _write_tar_gz(
        tmp_path / "windows.tar.gz", [("config.yaml", b"version: 2\n"), (name, b"x")]
    )
    report = verify_backup(archive)
    assert report.ok is False
    assert report.issues == [issue]


@pytest.mark.parametrize(
    ("name", "member_type", "linkname", "issue"),
    [
        (".git", tarfile.DIRTYPE, "", "Excluded or sensitive file in archive: .git"),
        (
            "source/hard",
            tarfile.LNKTYPE,
            "config.yaml",
            "Unsafe link member in archive: source/hard -> config.yaml",
        ),
        (
            "source/pipe",
            tarfile.FIFOTYPE,
            "",
            "Unsupported special member in archive: source/pipe",
        ),
    ],
)
def test_verify_backup_rejects_vcs_directory_hardlink_and_fifo(
    tmp_path, name, member_type, linkname, issue
):
    archive = tmp_path / "special.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.addfile(tarfile.TarInfo("config.yaml"))
        info = tarfile.TarInfo(name)
        info.type = member_type
        info.linkname = linkname
        tar.addfile(info)
    report = verify_backup(archive)
    assert report.ok is False
    assert report.issues == [issue]


def test_verify_backup_rejects_duplicate_members(tmp_path):
    archive = _write_tar_gz(
        tmp_path / "duplicate.tar.gz",
        [("config.yaml", b"version: 2\n"), ("config.yaml", b"version: 1\n")],
    )
    report = verify_backup(archive)
    assert report.ok is False
    assert report.issues == ["Duplicate member in archive: config.yaml"]


def test_verify_backup_accepts_config_yml(tmp_path):
    report = verify_backup(_write_tar_gz(tmp_path / "yml.tar.gz", [("config.yml", b"version: 2\n")]))
    assert report.ok is True
    assert report.issues == []


def test_verify_backup_rejects_missing_config_empty_and_corrupt(tmp_path, capsys):
    no_cfg = _write_tar_gz(tmp_path / "no-cfg.tar.gz", [("source/post.md", b"hi\n")])
    no_cfg_report = verify_backup(no_cfg)
    assert no_cfg_report.ok is False
    assert any("config" in i.lower() for i in no_cfg_report.issues)

    empty = _write_tar_gz(tmp_path / "empty.tar.gz", [])
    empty_report = verify_backup(empty)
    assert empty_report.ok is False
    assert any("no files" in i.lower() for i in empty_report.issues)

    corrupt = tmp_path / "corrupt.tar.gz"
    corrupt.write_bytes(b"not a gzip tar archive")
    assert main(["backup", "--verify", str(corrupt)]) == 1
    out = capsys.readouterr().out
    assert "Backup verification failed:" in out
    assert "Corrupt or unreadable" in out

    missing = tmp_path / "does-not-exist.tar.gz"
    assert main(["backup", "--verify", str(missing), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["verified"] is False
    assert any("does not exist" in i.lower() for i in payload["issues"])


def test_verify_backup_supports_custom_config_name(tmp_path):
    root = _make_backup_site(tmp_path)
    custom_cfg = root / "custom.yaml"
    custom_cfg.write_text(
        (root / "config.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    assert main(["backup", "--config", str(custom_cfg), "--verify"]) == 0
