"""Phase 1.9: no external CDN - self-hosted Vazirmatn, Tailwind without npx downloads."""

from __future__ import annotations

import logging
import re
import stat
import sys

import pytest
from core.config import Config
from processor import tailwind_processor
from processor.tailwind_processor import build_tailwind, resolve_tailwind_command

from tests.site_factory import REPO_ROOT, THEMES_ROOT, build_site, make_site, read

FORBIDDEN = re.compile(
    r"fonts\.googleapis\.com|fonts\.gstatic\.com|unpkg\.com|cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com"
)
TEXT_SUFFIXES = {".html", ".css", ".js", ".json", ".xml", ".txt", ".yaml", ".yml", ".md"}
FONT_DIR = "output/assets/wg/fonts/vazirmatn"


def _external_refs(folder):
    hits = []
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix in TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8", errors="ignore")
            hits += [f"{path}: {m.group(0)}" for m in FORBIDDEN.finditer(text)]
    return hits


@pytest.mark.parametrize("language", ["fa", "en"])
def test_built_site_makes_no_cdn_requests(tmp_path, monkeypatch, language):
    root = make_site(tmp_path / "site", {"site": {"language": language}})
    monkeypatch.chdir(root)
    build_site(root)
    assert _external_refs(root / "output") == []


def test_shipped_sources_reference_no_cdn():
    folders = [
        THEMES_ROOT,
        REPO_ROOT / "styles",
        REPO_ROOT / "site-theme",
        REPO_ROOT / "packages" / "wg-core" / "core",
        REPO_ROOT / "packages" / "wg-core" / "plugins",
        REPO_ROOT / "packages" / "wg-commerce",
    ]
    hits = [hit for folder in folders if folder.exists() for hit in _external_refs(folder)]
    assert hits == []


def test_persian_site_self_hosts_vazirmatn(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site", {"site": {"language": "fa", "base_url": "https://example.com/repo"}}
    )
    monkeypatch.chdir(root)
    build_site(root)
    font_dir = root / FONT_DIR
    assert (font_dir / "Vazirmatn-Variable.woff2").stat().st_size > 50_000
    assert "SIL OPEN FONT LICENSE" in (font_dir / "OFL.txt").read_text(encoding="utf-8")
    css = (font_dir / "vazirmatn.css").read_text(encoding="utf-8")
    assert 'url("Vazirmatn-Variable.woff2")' in css  # relative: works under any base_path
    html = read(root, "output/index.html")
    assert 'href="/repo/assets/wg/fonts/vazirmatn/vazirmatn.css"' in html


def test_english_site_has_no_bundled_font(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    build_site(root)
    assert not (root / FONT_DIR).exists()
    assert "vazirmatn.css" not in read(root, "output/index.html")


@pytest.mark.parametrize(("font", "expected"), [("none", False), ("vazirmatn", True)])
def test_site_font_setting(tmp_path, monkeypatch, font, expected):
    language = "fa" if font == "none" else "en"
    root = make_site(tmp_path / "site", {"site": {"language": language, "font": font}})
    monkeypatch.chdir(root)
    build_site(root)
    assert (root / FONT_DIR).exists() is expected


# -- Tailwind --------------------------------------------------------------------


def _tailwind_config(tmp_path, **overrides):
    config = Config()
    settings = {
        "enabled": True,
        "input": str(tmp_path / "in.css"),
        "output": str(tmp_path / "out.css"),
        "config": str(tmp_path / "tailwind.config.js"),
        "binary": "",
        "allow_npx": False,
    }
    settings.update(overrides)
    config.settings["experimental"]["tailwind"] = settings
    return config


def _no_cli(monkeypatch, *, npx: bool = True):
    def which(name):
        return "/usr/bin/npx" if (npx and name == "npx") else None

    monkeypatch.setattr(tailwind_processor.shutil, "which", which)


def test_npx_is_not_used_unless_allowed(monkeypatch):
    _no_cli(monkeypatch)
    assert resolve_tailwind_command({"allow_npx": False}) is None
    assert resolve_tailwind_command({"allow_npx": True}) == ["/usr/bin/npx", "tailwindcss"]


def test_prebuilt_output_is_kept_without_a_cli(tmp_path, monkeypatch, caplog):
    _no_cli(monkeypatch)
    (tmp_path / "out.css").write_text("/* prebuilt */", encoding="utf-8")
    calls = []
    monkeypatch.setattr(tailwind_processor.subprocess, "run", lambda *a, **k: calls.append(a))
    with caplog.at_level(logging.WARNING, logger=tailwind_processor.__name__):
        build_tailwind(_tailwind_config(tmp_path))
    assert calls == []
    assert "prebuilt" in caplog.text
    assert (tmp_path / "out.css").read_text(encoding="utf-8") == "/* prebuilt */"


def test_missing_cli_and_output_fails_with_instructions(tmp_path, monkeypatch):
    _no_cli(monkeypatch)
    with pytest.raises(RuntimeError, match="experimental.tailwind.binary"):
        build_tailwind(_tailwind_config(tmp_path))


def test_missing_binary_path_fails(tmp_path):
    with pytest.raises(RuntimeError, match="does not exist"):
        build_tailwind(_tailwind_config(tmp_path, binary=str(tmp_path / "nope")))


@pytest.mark.skipif(sys.platform == "win32", reason="uses a POSIX shell script as the CLI")
def test_configured_binary_is_used(tmp_path):
    fake = tmp_path / "tailwindcss"
    fake.write_text(
        '#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\necho "built" > "$2"\n',
        encoding="utf-8",
    )
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    (tmp_path / "in.css").write_text("@tailwind base;", encoding="utf-8")
    build_tailwind(_tailwind_config(tmp_path, binary=str(fake)))
    assert (tmp_path / "out.css").read_text(encoding="utf-8").strip() == "built"
