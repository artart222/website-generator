"""Phase 5: pages rendered in parallel give the same output as a serial build."""

from __future__ import annotations

import multiprocessing
import time
from pathlib import Path
from typing import ClassVar

import pytest
import yaml

from tests.site_factory import build_site, page

POSTS = 120
CAN_FORK = "fork" in multiprocessing.get_all_start_methods()


def _scaffold(root: Path, language: str = "en") -> Path:
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    scaffold_starter(root, "blog", FileSystemManager(), language=language)
    posts = root / "source" / "blogs"
    posts.mkdir(parents=True, exist_ok=True)
    for index in range(POSTS):
        (posts / f"post-{index:04d}.md").write_text(
            page(
                f"Post {index}",
                f"Body {index} with [a link](/about/) and **bold**.",
                date=f"2026-02-{1 + index % 28:02d}",
                tags=[f"tag{index % 7}", "common"],
            ),
            encoding="utf-8",
        )
    return root


def _set_build(root: Path, **values) -> None:
    path = root / "config.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    config.setdefault("build", {}).update(values)
    path.write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def _snapshot(output: Path) -> dict[str, bytes]:
    return {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in sorted(output.rglob("*"))
        if path.is_file()
    }


def _build(root: Path, monkeypatch, **build) -> dict[str, bytes]:
    _set_build(root, **build)
    monkeypatch.chdir(root)
    build_site(root)
    return _snapshot(root / "output")


MODES = [
    "thread",
    pytest.param("process", marks=pytest.mark.skipif(not CAN_FORK, reason="no fork")),
]


@pytest.mark.parametrize("language", ["en", "fa"])
@pytest.mark.parametrize("mode", MODES)
def test_parallel_output_is_identical_to_serial(tmp_path, monkeypatch, mode, language):
    root = _scaffold(tmp_path / "site", language)
    serial = _build(root, monkeypatch, workers=1)
    parallel = _build(root, monkeypatch, workers=4, parallel_mode=mode)
    assert len(serial) > POSTS
    assert serial.keys() == parallel.keys()
    different = [name for name in serial if serial[name] != parallel[name]]
    assert different == []


def _config(build):
    from core.config import Config

    config = Config()
    config.settings = {"build": build}
    return config


def test_workers_auto_uses_the_cpus(monkeypatch):
    from core import rendering

    monkeypatch.setattr(rendering, "_cpu_count", lambda: 6)
    assert rendering.render_workers(_config({"workers": "auto"})) == (6, "auto")
    assert rendering.render_workers(_config({})) == (1, "auto")


@pytest.mark.parametrize(
    "build",
    [{"workers": 0}, {"workers": "many"}, {"workers": 2, "parallel_mode": "gpu"}],
)
def test_bad_worker_settings_are_refused(build):
    from core.errors import BuildError
    from core.rendering import render_workers

    with pytest.raises(BuildError):
        render_workers(_config(build))


def test_auto_mode_avoids_fork_with_other_threads(monkeypatch):
    import threading

    from core import rendering

    monkeypatch.setattr(threading, "active_count", lambda: 3)
    assert rendering.parallel_mode("auto") == "thread"
    assert rendering.parallel_mode("process") == "thread"
    assert rendering.parallel_mode("thread") == "thread"
    monkeypatch.setattr(threading, "active_count", lambda: 1)
    if CAN_FORK:
        assert rendering.parallel_mode("auto") == "process"
    monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: ["spawn"])
    assert rendering.parallel_mode("process") == "thread"


class RecordingPlugin:
    """Records page hooks (imported by reference from the test config)."""

    events: ClassVar[list[tuple[str, str]]] = []

    def before_page_rendered(self, page):
        RecordingPlugin.events.append(("before", str(page.title)))
        page.metadata["seen_before"] = True

    def after_page_rendered(self, page):
        RecordingPlugin.events.append(("after", str(page.title)))


@pytest.mark.parametrize("mode", MODES)
def test_page_hooks_run_once_per_page_in_the_main_process(tmp_path, monkeypatch, mode):
    from plugins.base_plugin import BasePlugin

    plugin_class = type("RecordingPlugin", (RecordingPlugin, BasePlugin), {})
    monkeypatch.setattr(
        "tests.test_parallel_build.RecordingHook", plugin_class, raising=False
    )
    root = _scaffold(tmp_path / "site")
    path = root / "config.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    config["extensions"]["enabled"].append("tests.test_parallel_build:RecordingHook")
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    RecordingPlugin.events = []
    _build(root, monkeypatch, workers=3, parallel_mode=mode)
    before = [title for kind, title in RecordingPlugin.events if kind == "before"]
    after = [title for kind, title in RecordingPlugin.events if kind == "after"]
    assert len(before) == len(after) > POSTS
    assert before == after  # the same page order both times


@pytest.mark.parametrize("mode", MODES)
def test_a_failing_page_fails_the_parallel_build(tmp_path, monkeypatch, mode):
    from core.errors import BuildError
    from core.rendering import PageRenderer

    root = _scaffold(tmp_path / "site")
    original = PageRenderer.render_page

    def broken(self, page, header, navigation_items):
        if str(page.title) == "Post 7":
            raise ValueError("boom")
        return original(self, page, header, navigation_items)

    monkeypatch.setattr(PageRenderer, "render_page", broken)
    with pytest.raises((BuildError, ValueError), match="boom"):
        _build(root, monkeypatch, workers=2, parallel_mode=mode)


def test_cli_workers_flag(tmp_path, monkeypatch):
    import cli

    parser = cli.build_parser()
    assert parser.parse_args(["build", "-j", "4"]).workers == "4"
    assert parser.parse_args(["build", "--workers", "auto"]).workers == "auto"
    with pytest.raises(SystemExit):
        parser.parse_args(["build", "--workers", "0"])

    root = _scaffold(tmp_path / "site")
    monkeypatch.chdir(root)
    project = cli.build_project(str(root / "config.yaml"), workers="2")
    assert project.config.get("build.workers") == 2
    assert (root / "output" / "index.html").is_file()


def test_parallel_benchmark(tmp_path, monkeypatch, capsys):
    """Times a serial and an ``auto`` build of the same site (reported, not asserted)."""
    root = _scaffold(tmp_path / "site")
    timings = {}
    outputs = {}
    for label, build in (("serial", {"workers": 1}), ("auto", {"workers": "auto"})):
        started = time.perf_counter()
        outputs[label] = _build(root, monkeypatch, **build)
        timings[label] = time.perf_counter() - started
    assert outputs["serial"] == outputs["auto"]
    with capsys.disabled():
        print(
            f"\n{POSTS} posts: serial {timings['serial']:.2f}s, "
            f"workers=auto {timings['auto']:.2f}s"
        )
