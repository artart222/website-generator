"""Phase 1.2: per-build work happens once, not once per page."""

from __future__ import annotations

import json
from pathlib import Path

from core import discovery as discovery_module
from core.runtime_manager import RuntimeManager
from utils.fs_manager import FileSystemManager

from tests.site_factory import build_site, make_site, page

MANY_POSTS = {f"source/blog/post-{n}.md": page(f"Post {n}", date="2026-01-01") for n in range(12)}


def test_runtime_manifest_is_written_once_per_build(tmp_path, monkeypatch):
    writes: list[str] = []
    original = FileSystemManager.write_file

    def counting_write(self, path, content, *args, **kwargs):
        writes.append(str(path))
        return original(self, path, content, *args, **kwargs)

    monkeypatch.setattr(FileSystemManager, "write_file", counting_write)
    root = make_site(tmp_path / "site", files=MANY_POSTS)
    monkeypatch.chdir(root)
    build_site(root)

    written = [Path(p).as_posix() for p in writes]
    assert sum(p.endswith("runtime/manifest.json") for p in written) == 1
    assert sum(p.endswith("runtime/public-config.json") for p in written) == 1
    manifest = json.loads((root / "output/runtime/manifest.json").read_text(encoding="utf-8"))
    assert isinstance(manifest, dict)


def test_runtime_get_context_writes_nothing(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    project = build_site(root)
    (root / "output/runtime/manifest.json").unlink()
    manager: RuntimeManager = project.context.runtime_manager
    context = manager.get_context()
    assert "runtime" in context
    assert not (root / "output/runtime/manifest.json").exists()
    manager.emit_manifest()
    assert (root / "output/runtime/manifest.json").exists()


def test_shared_context_is_computed_once_per_build(tmp_path, monkeypatch):
    calls = {"runtime": 0, "theme": 0}
    original_runtime = RuntimeManager.get_context

    def counting_runtime(self):
        calls["runtime"] += 1
        return original_runtime(self)

    from core.theme_manager import ThemeManager

    original_theme = ThemeManager.get_theme_context

    def counting_theme(self):
        calls["theme"] += 1
        return original_theme(self)

    monkeypatch.setattr(RuntimeManager, "get_context", counting_runtime)
    monkeypatch.setattr(ThemeManager, "get_theme_context", counting_theme)
    root = make_site(tmp_path / "site", files=MANY_POSTS)
    monkeypatch.chdir(root)
    build_site(root)
    # One render pass plus emit_manifest's return value.
    assert calls["runtime"] <= 2
    assert calls["theme"] == 1


def test_one_markdown_processor_per_build(tmp_path, monkeypatch):
    created: list[str] = []
    original = discovery_module.create_content_processor

    def counting_factory(name, *args):
        created.append(name)
        return original(name, *args)

    monkeypatch.setattr(discovery_module, "create_content_processor", counting_factory)
    root = make_site(tmp_path / "site", files=MANY_POSTS)
    monkeypatch.chdir(root)
    build_site(root)
    assert created == ["md"]


def test_reused_processor_does_not_leak_metadata():
    from processor.factory import create_content_processor

    processor = create_content_processor("md")
    processor.process(page("Has Front Matter", summary="Only for A"))
    assert processor.get_metadata()["title"] == "Has Front Matter"
    html = processor.process("Plain body without front matter.\n")
    assert "Plain body" in html
    assert processor.get_metadata() == {}
