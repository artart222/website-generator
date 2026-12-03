"""PageKeyWordExtractor must stay linear in the number of pages (item 0.5)."""

from __future__ import annotations

import time
from pathlib import Path

import plugins.keywords_extractor as kw
import pytest
from plugins.keywords_extractor import PageKeyWordExtractor, extract_keywords


class _Page:
    def __init__(self, html: str, keywords=None) -> None:
        self.processed_content = html
        self.keywords = list(keywords or [])


class _Site:
    def __init__(self) -> None:
        self.pages: list[_Page] = []

    def get_pages(self) -> list[_Page]:
        return self.pages


def test_extract_keywords_orders_by_tag_priority_and_dedupes():
    html = "<p><em>soft</em></p><h2>Tea</h2><h1>Copper</h1><strong>Tea</strong>"
    assert extract_keywords(html) == ["Copper", "Tea", "soft"]


def test_author_keywords_are_kept():
    plugin = PageKeyWordExtractor()
    page = _Page("<h1>Generated</h1>", keywords=["manual"])
    plugin.after_page_parsed(site=_Site(), page=page)
    assert page.keywords == ["manual"]


def _run_discovery_like_build(page_count: int, monkeypatch) -> int:
    """Fire the hook the way discovery does (once per page, after add_page)
    and return how many HTML documents were parsed."""
    parses = 0
    real_soup = kw.BeautifulSoup

    def counting_soup(*args, **kwargs):
        nonlocal parses
        parses += 1
        return real_soup(*args, **kwargs)

    monkeypatch.setattr(kw, "BeautifulSoup", counting_soup)
    plugin = PageKeyWordExtractor()
    site = _Site()
    for index in range(page_count):
        page = _Page(f"<h1>Post {index}</h1><p>body</p>")
        site.pages.append(page)
        plugin.after_page_parsed(site=site, page=page)
    assert all(page.keywords for page in site.pages)
    return parses


@pytest.mark.parametrize("page_count", [10, 500])
def test_each_page_is_parsed_exactly_once(page_count, monkeypatch):
    # The old implementation re-parsed every page on every hook call:
    # n * (n + 1) / 2 parses (125,250 for 500 pages).
    assert _run_discovery_like_build(page_count, monkeypatch) == page_count


def test_full_build_with_many_posts_stays_fast(tmp_path: Path, monkeypatch):
    """Benchmark guard: 400 short posts took ~8s before the fix and ~0.5s after."""
    import shutil

    from core.config import Config
    from core.project import Project

    repo_root = Path(__file__).resolve().parent.parent
    shutil.copytree(repo_root / "themes" / "minimal-blog", tmp_path / "themes" / "minimal-blog")
    source = tmp_path / "source"
    source.mkdir()
    for index in range(400):
        (source / f"post-{index:04d}.md").write_text(
            f"---\ntitle: Post {index}\n---\n\n# Heading {index}\n\n**bold {index}** text\n",
            encoding="utf-8",
        )
    monkeypatch.chdir(tmp_path)
    config = Config()
    config.settings["site"]["navigation"] = []
    config.settings["content"]["source_directory"] = "./source"
    config.settings["build"]["output_directory"] = "./output"
    config.settings["extensions"]["enabled"] = ["PageKeyWordExtractor"]

    started = time.perf_counter()
    Project(config).build()
    elapsed = time.perf_counter() - started

    assert (tmp_path / "output").is_dir()
    assert elapsed < 6, f"400-post build took {elapsed:.1f}s (O(n^2) regression?)"
