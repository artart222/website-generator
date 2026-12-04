"""Item 0.5: a 1,000-post site builds in a few seconds with the default plugins.

The site is the ``blog`` starter (``wg init``), so the plugin list is the one
new users get: wg-seo, collection index, special pages, keywords, sitemap,
tags/categories and feeds. It takes about 1 second on a laptop; the limit
leaves room for slower CI runners (Windows) without hiding an O(n^2)
regression, which made 200 posts take 14 seconds before the fix.
"""

from __future__ import annotations

import time
from pathlib import Path

from tests.site_factory import build_site

POSTS = 1000
LIMIT_SECONDS = 20.0


def _post(index: int) -> str:
    return (
        "---\n"
        f"title: Post {index}\n"
        f"date: 2026-01-{1 + index % 28:02d}\n"
        f"tags: [tag{index % 20}, common]\n"
        f"categories: [cat{index % 5}]\n"
        f"summary: Summary of post {index}.\n"
        "---\n\n"
        f"# Heading {index}\n\n"
        f"Some **bold {index}** text with a [link](https://example.com/{index}).\n\n"
        "## Section\n\n- one\n- two\n"
    )


def test_thousand_post_blog_builds_in_a_few_seconds(tmp_path: Path, monkeypatch):
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    root = tmp_path / "site"
    scaffold_starter(root, "blog", FileSystemManager())
    posts = root / "source" / "blogs"
    posts.mkdir(parents=True, exist_ok=True)
    for index in range(POSTS):
        (posts / f"post-{index:04d}.md").write_text(_post(index), encoding="utf-8")
    monkeypatch.chdir(root)

    started = time.perf_counter()
    build_site(root)
    elapsed = time.perf_counter() - started

    pages = [
        path
        for path in (root / "output" / "blog").iterdir()
        if path.name.startswith("post-")
    ]
    assert len(pages) == POSTS
    assert (root / "output" / "sitemap.xml").is_file()
    assert (root / "output" / "tags").is_dir()
    assert elapsed < LIMIT_SECONDS, (
        f"{POSTS}-post build took {elapsed:.1f}s (limit {LIMIT_SECONDS}s)"
    )


def test_thousand_post_blog_builds_in_parallel_with_the_same_output(
    tmp_path: Path, monkeypatch
):
    """Phase 5: the same site with ``build.workers: 4`` gives byte-identical output."""
    import yaml
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    root = tmp_path / "site"
    scaffold_starter(root, "blog", FileSystemManager())
    posts = root / "source" / "blogs"
    posts.mkdir(parents=True, exist_ok=True)
    for index in range(POSTS):
        (posts / f"post-{index:04d}.md").write_text(_post(index), encoding="utf-8")
    monkeypatch.chdir(root)

    def build(workers: int) -> tuple[float, dict[str, bytes]]:
        config_path = root / "config.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        config.setdefault("build", {})["workers"] = workers
        config_path.write_text(
            yaml.safe_dump(config, sort_keys=False), encoding="utf-8"
        )
        started = time.perf_counter()
        build_site(root)
        elapsed = time.perf_counter() - started
        output = root / "output"
        files = {
            p.relative_to(output).as_posix(): p.read_bytes()
            for p in output.rglob("*")
            if p.is_file()
        }
        return elapsed, files

    serial_time, serial = build(1)
    parallel_time, parallel = build(4)
    print(f"\n{POSTS} posts: serial {serial_time:.2f}s, 4 workers {parallel_time:.2f}s")
    assert serial == parallel
    assert parallel_time < LIMIT_SECONDS
