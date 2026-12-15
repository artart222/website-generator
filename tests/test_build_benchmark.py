"""Benchmark the default blog starter's build scaling and parallel output.

The serial benchmark builds equivalent 100-post and 1,000-post sites in the
same test run, then compares their build times. The 25x ceiling is deliberately
well above the 10x increase expected from linear work, while still catching
the roughly 100x increase expected from quadratic work. Measuring both sizes
on the same machine avoids a wall-clock threshold that flakes on slower or
coverage-instrumented runners.

The separate parallel-build test below retains its existing wall-clock guard
and byte-for-byte output comparison.
"""

from __future__ import annotations

import time
from pathlib import Path

from tests.site_factory import build_site

POSTS = 1000
SMALL_POSTS = 100
MAX_SCALING_FACTOR = 25.0
# Retained for the existing parallel-build test; the serial benchmark does
# not use a fixed wall-clock limit.
LIMIT_SECONDS = 20.0


def _post(index: int) -> str:
    return (
        "---\\n"
        f"title: Post {index}\\n"
        f"date: 2026-01-{1 + index % 28:02d}\\n"
        f"tags: [tag{index % 20}, common]\\n"
        f"categories: [cat{index % 5}]\\n"
        f"summary: Summary of post {index}.\\n"
        "---\\n\\n"
        f"# Heading {index}\\n\\n"
        f"Some **bold {index}** text with a [link](https://example.com/{index}).\\n\\n"
        "## Section\\n\\n- one\\n- two\\n"
    )


def _prepare_blog_site(root: Path, post_count: int) -> None:
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    scaffold_starter(root, "blog", FileSystemManager())
    posts = root / "source" / "blogs"
    posts.mkdir(parents=True, exist_ok=True)
    for index in range(post_count):
        (posts / f"post-{index:04d}.md").write_text(_post(index), encoding="utf-8")


def test_thousand_post_blog_builds_in_a_few_seconds(tmp_path: Path, monkeypatch):
    small_root = tmp_path / "small-site"
    large_root = tmp_path / "large-site"
    _prepare_blog_site(small_root, SMALL_POSTS)
    _prepare_blog_site(large_root, POSTS)

    monkeypatch.chdir(small_root)
    started = time.perf_counter()
    build_site(small_root)
    small_elapsed = time.perf_counter() - started

    monkeypatch.chdir(large_root)
    started = time.perf_counter()
    build_site(large_root)
    large_elapsed = time.perf_counter() - started

    scaling_factor = large_elapsed / small_elapsed
    print(
        f"\\nBuild scaling: {SMALL_POSTS} posts {small_elapsed:.2f}s, "
        f"{POSTS} posts {large_elapsed:.2f}s "
        f"({scaling_factor:.1f}x; limit {MAX_SCALING_FACTOR:.1f}x)"
    )

    pages = [
        path
        for path in (large_root / "output" / "blog").iterdir()
        if path.name.startswith("post-")
    ]
    assert len(pages) == POSTS
    assert (large_root / "output" / "sitemap.xml").is_file()
    assert (large_root / "output" / "tags").is_dir()
    assert scaling_factor < MAX_SCALING_FACTOR, (
        f"Build scaling was {scaling_factor:.1f}x for {SMALL_POSTS} to {POSTS} "
        f"posts (limit {MAX_SCALING_FACTOR:.1f}x; "
        f"{SMALL_POSTS}-post build {small_elapsed:.2f}s, "
        f"{POSTS}-post build {large_elapsed:.2f}s)"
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
    print(f"\\n{POSTS} posts: serial {serial_time:.2f}s, 4 workers {parallel_time:.2f}s")
    assert serial == parallel
    assert parallel_time < LIMIT_SECONDS
