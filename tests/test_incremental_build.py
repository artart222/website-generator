"""Phase 1.1: incremental builds track templates/config/data and remove orphans."""

from __future__ import annotations

import json

import pytest
from core.build_cache import MANIFEST_FILENAME
from utils.fs_manager import FileSystemManager

from tests.site_factory import build_site, make_site, page, read

FILES = {
    "source/blog/alpha.md": page("Alpha", "Alpha body.", date="2026-01-03"),
    "source/blog/beta.md": page("Beta", "Beta body.", date="2026-01-04"),
}
OVERRIDES = {
    "build": {"incremental": True},
    "experimental": {"export_data": {"enabled": True, "output_dir": "./output/data"}},
}


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", OVERRIDES, FILES)
    monkeypatch.chdir(root)
    build_site(root)
    return root


@pytest.fixture
def html_writes(monkeypatch):
    written: list[str] = []
    original = FileSystemManager.write_file

    def recording(self, path, content, *args, **kwargs):
        if str(path).endswith(".html"):
            written.append(str(path))
        return original(self, path, content, *args, **kwargs)

    monkeypatch.setattr(FileSystemManager, "write_file", recording)
    return written


def _rel(root, paths):
    output = (root / "output").resolve()
    return sorted((root / p).resolve().relative_to(output).as_posix() for p in paths)


def test_unchanged_site_renders_nothing(site, html_writes):
    build_site(site)
    assert html_writes == []


def test_editing_one_post_rerenders_only_that_post(site, html_writes):
    (site / "source/blog/alpha.md").write_text(
        page("Alpha", "Alpha body, edited.", date="2026-01-03"), encoding="utf-8"
    )
    build_site(site)
    assert _rel(site, html_writes) == ["blog/alpha/index.html"]
    assert "edited" in read(site, "output/blog/alpha/index.html")


def test_template_change_rerenders_pages(site, html_writes):
    layout = site / "themes/minimal-blog/layouts/document.html"
    layout.write_text(
        layout.read_text(encoding="utf-8").replace("</article>", "<p>TEMPLATE-V2</p></article>"),
        encoding="utf-8",
    )
    build_site(site)
    assert "TEMPLATE-V2" in read(site, "output/blog/alpha/index.html")
    assert "TEMPLATE-V2" in read(site, "output/about/index.html")


def test_partial_and_translation_changes_rerender(site):
    header = site / "themes/minimal-blog/partials/header.html"
    header.write_text(header.read_text(encoding="utf-8") + "<!-- HEADER-V2 -->", encoding="utf-8")
    build_site(site)
    assert "HEADER-V2" in read(site, "output/blog/beta/index.html")

    (site / "locales").mkdir()
    (site / "locales/en.json").write_text(json.dumps({"nav.primary": "Main menu"}), "utf-8")
    build_site(site)
    assert 'aria-label="Main menu"' in read(site, "output/blog/beta/index.html")


def test_config_and_data_changes_rerender(site):
    config = (site / "config.yaml").read_text(encoding="utf-8")
    (site / "config.yaml").write_text(config.replace("Test Site", "Renamed Site"), "utf-8")
    build_site(site)
    assert "Renamed Site" in read(site, "output/blog/alpha/index.html")

    data_dir = site / "source/data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "settings.json").write_text('{"x": 1}', encoding="utf-8")
    html_before = (site / "output/blog/alpha/index.html").stat().st_mtime_ns
    build_site(site)
    assert (site / "output/blog/alpha/index.html").stat().st_mtime_ns >= html_before


def test_new_post_updates_listings(site):
    (site / "source/blog/gamma.md").write_text(
        page("Gamma", "New.", date="2026-01-05"), encoding="utf-8"
    )
    build_site(site)
    assert "Gamma" in read(site, "output/blog/index.html")
    assert (site / "output/blog/gamma/index.html").exists()


def test_deleted_post_removes_html_and_data_json(site):
    assert (site / "output/blog/alpha/index.html").exists()
    assert (site / "output/data/blog/alpha/page.json").exists()
    (site / "source/blog/alpha.md").unlink()
    build_site(site)
    assert not (site / "output/blog/alpha").exists()
    assert not (site / "output/data/blog/alpha").exists()
    assert "Alpha" not in read(site, "output/blog/index.html")
    site_json = json.loads(read(site, "output/data/site.json"))
    assert all(p["title"] != "Alpha" for p in site_json["pages"])
    assert (site / "output/blog/beta/index.html").exists()


def test_renamed_slug_removes_old_output(site):
    (site / "source/blog/beta.md").write_text(
        page("Beta", "Beta body.", date="2026-01-04", slug="beta-renamed"), encoding="utf-8"
    )
    build_site(site)
    assert not (site / "output/blog/beta").exists()
    assert (site / "output/blog/beta-renamed/index.html").exists()


def test_orphan_cleanup_never_leaves_the_output_folder(site):
    outside = site / "keep-me.txt"
    outside.write_text("precious", encoding="utf-8")
    manifest_path = site / "output" / MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["outputs"] += ["../keep-me.txt", "../config.yaml", "/etc/hostname"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    build_site(site)
    assert outside.read_text(encoding="utf-8") == "precious"
    assert (site / "config.yaml").exists()


def test_manifest_lists_outputs(site):
    manifest = json.loads((site / "output" / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert manifest["version"] == 2
    assert "blog/alpha/index.html" in manifest["outputs"]
    assert "data/blog/alpha/page.json" in manifest["outputs"]
    assert "data/site.json" in manifest["outputs"]


def test_relative_data_dir_is_loaded(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", files={"source/data/shop.yaml": "phone: '021-1234'\n"})
    monkeypatch.chdir(root)
    project = build_site(root)
    data = project.context.site.data
    assert "021-1234" in json.dumps(data)


def test_datetime_change_updates_listings(site):
    # Beta is date-only 2026-01-04 (start of day). A later time that day should
    # sort Alpha first; the listing hash must see the full datetime.
    (site / "source/blog/alpha.md").write_text(
        page("Alpha", "Alpha body.", date="2026-01-04 18:30:00"), encoding="utf-8"
    )
    build_site(site)
    html = read(site, "output/blog/index.html")
    assert html.index("Alpha") < html.index("Beta")
