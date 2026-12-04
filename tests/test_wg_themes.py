"""The bundled themes ship in the wg-themes package (found without a themes/ folder)."""

from __future__ import annotations

import tomllib

import pytest
import wg_themes
from core.theme_locator import (
    _load_roots,
    available_themes,
    find_theme,
    installed_theme_roots,
)

from tests.site_factory import REPO_ROOT, THEMES_ROOT, build_site, make_site, read

BUNDLED = ["docs-basic", "editorial-ledger", "midnight-zine", "minimal-blog", "sunlit-notes"]


def test_package_ships_the_five_themes():
    assert wg_themes.available_themes() == BUNDLED
    assert wg_themes.themes_root().resolve() == THEMES_ROOT.resolve()
    assert wg_themes.theme_path("minimal-blog") == wg_themes.themes_root() / "minimal-blog"
    assert wg_themes.theme_path("nope") is None


def test_package_data_and_entry_point_are_declared():
    data = tomllib.loads(
        (REPO_ROOT / "packages" / "wg-themes" / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert data["project"]["entry-points"]["wg.themes"] == {"bundled": "wg_themes:themes_root"}
    assert "themes/**/*" in data["tool"]["setuptools"]["package-data"]["wg_themes"]
    version = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    for pyproject in ("pyproject.toml", "packages/wg-core/pyproject.toml"):
        deps = tomllib.loads((REPO_ROOT / pyproject).read_text(encoding="utf-8"))["project"]["dependencies"]
        assert f"wg-themes=={version}" in deps, pyproject


def test_installed_roots_include_the_bundled_themes():
    roots = [root.resolve() for root in installed_theme_roots()]
    assert wg_themes.themes_root().resolve() in roots


def test_project_theme_wins_over_the_installed_one(tmp_path):
    own = tmp_path / "themes" / "minimal-blog"
    own.mkdir(parents=True)
    (own / "theme.yaml").write_text("name: minimal-blog\n", encoding="utf-8")
    assert find_theme("minimal-blog", tmp_path) == own
    # An empty folder (or one with only junk files) is not a theme.
    (tmp_path / "themes" / "sunlit-notes").mkdir()
    (tmp_path / "themes" / "sunlit-notes" / ".DS_Store").write_bytes(b"")
    assert find_theme("sunlit-notes", tmp_path) == wg_themes.theme_path("sunlit-notes")
    assert find_theme("does-not-exist", tmp_path) is None
    assert set(BUNDLED) <= set(available_themes(tmp_path))


def test_a_broken_theme_entry_point_is_skipped(tmp_path, caplog):
    def broken():
        raise ImportError("missing module")

    good = tmp_path / "good"
    good.mkdir()
    assert _load_roots([("broken", broken), ("good", lambda: lambda: good)]) == (good,)
    assert "broken" in caplog.text


@pytest.mark.parametrize("theme", BUNDLED)
def test_a_site_without_a_themes_folder_builds_with_each_bundled_theme(tmp_path, theme):
    root = make_site(tmp_path / "site", {"theme": {"name": theme}})
    import shutil

    shutil.rmtree(root / "themes")
    build_site(root)
    assert "<html" in read(root, "output/index.html")
