"""Regression tests: `wg serve`/`wg watch` rebuild after config edits.

Editing the site config (``config.yaml``, the project's site file) or ``theme.settings.yaml`` while the
dev server runs must rebuild the site with the new values, never with a stale
cached config or theme, and the watch loop must keep running.
"""

from __future__ import annotations

import argparse
import threading
import time
from pathlib import Path
from typing import Self

import yaml

from cli import _watch_and_rebuild
from tests.site_factory import build_site, make_site

TIMEOUT = 15.0


class _Session:
    """Run the real watch-and-rebuild loop (polling) in a background thread."""

    def __init__(self, root: Path, *, full: bool = False) -> None:
        self.root = root
        self.rebuilt = threading.Semaphore(0)
        self.stop = threading.Event()
        self.errors: list[BaseException] = []
        args = argparse.Namespace(
            config=str(root / "config.yaml"),
            force=False,
            full=full,
            interval=0.05,
            poll=True,
        )
        self.thread = threading.Thread(target=self._run, args=(args,), daemon=True)

    def _run(self, args: argparse.Namespace) -> None:
        try:
            _watch_and_rebuild(args, self.stop, on_rebuilt=self.rebuilt.release)
        except Exception as exc:  # noqa: BLE001 - reported by the test
            self.errors.append(exc)

    def __enter__(self) -> Self:
        self.thread.start()
        time.sleep(0.3)  # let the polling watcher take its first snapshot
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop.set()
        self.thread.join(timeout=TIMEOUT)
        assert not self.thread.is_alive(), "watch loop did not stop (deadlock?)"
        assert not self.errors, self.errors

    def wait_until(self, predicate) -> None:
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            self.rebuilt.acquire(timeout=0.2)
            if predicate():
                return
        raise AssertionError("no rebuild produced the expected output")


def _edit_config(root: Path, change) -> None:
    path = root / "config.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def _index(root: Path) -> str:
    return (root / "output" / "index.html").read_text(encoding="utf-8")


def _css(root: Path) -> str:
    return "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in (root / "output").rglob("*.css")
    )


def _site(tmp_path: Path, monkeypatch, settings: str = "tokens: {}\n") -> Path:
    root = make_site(tmp_path / "site", {"site": {"name": "Before Title"}})
    (root / "theme.settings.yaml").write_text(settings, encoding="utf-8")
    monkeypatch.chdir(root)
    build_site(root)
    return root


def test_editing_the_site_name_rebuilds_with_the_new_name(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch)
    assert "Before Title" in _index(root)
    with _Session(root) as session:
        _edit_config(root, lambda d: d["site"].update(name="After Title"))
        session.wait_until(lambda: "After Title" in _index(root))
        # A second edit still works: the watcher was recreated cleanly.
        _edit_config(root, lambda d: d["site"].update(name="Third Title"))
        session.wait_until(lambda: "Third Title" in _index(root))
    assert "Before Title" not in _index(root)


def test_switching_theme_name_rebuilds_with_the_new_theme(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch)
    before = _css(root)
    with _Session(root) as session:
        _edit_config(root, lambda d: d["theme"].update(name="docs-basic"))
        session.wait_until(
            lambda: _css(root) != before and "Before Title" in _index(root)
        )


def test_editing_theme_settings_tokens_updates_the_css(tmp_path, monkeypatch):
    root = _site(tmp_path, monkeypatch)
    assert "#ab12cd" not in _css(root).lower()
    with _Session(root) as session:
        (root / "theme.settings.yaml").write_text(
            "tokens:\n  colors:\n    accent: '#ab12cd'\n", encoding="utf-8"
        )
        session.wait_until(lambda: "#ab12cd" in _css(root).lower())
        (root / "theme.settings.yaml").write_text(
            "tokens:\n  colors:\n    accent: '#00ff11'\n", encoding="utf-8"
        )
        session.wait_until(
            lambda: (
                "#00ff11" in _css(root).lower() and "#ab12cd" not in _css(root).lower()
            )
        )


def test_theme_settings_created_after_start_is_picked_up(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    build_site(root)
    with _Session(root) as session:
        (root / "theme.settings.yaml").write_text(
            "tokens:\n  colors:\n    accent: '#ab12cd'\n", encoding="utf-8"
        )
        session.wait_until(lambda: "#ab12cd" in _css(root).lower())


def test_missing_theme_settings_file_is_still_watched(tmp_path, monkeypatch):
    from core.bootstrap import bootstrap

    from cli import _collect_watch_paths

    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    config = bootstrap(str(root / "config.yaml"))
    paths = _collect_watch_paths(config, root / "config.yaml")
    assert (root / "theme.settings.yaml").resolve() in paths


def test_event_watcher_sees_a_watched_file_being_created(tmp_path):
    import pytest
    from core.watcher import create_watcher, watchdog_available

    if not watchdog_available():
        pytest.skip("watchdog is not installed")
    target = tmp_path / "theme.settings.yaml"
    watcher = create_watcher([target], interval=0.05)
    try:
        time.sleep(0.2)
        target.write_text("tokens: {}\n", encoding="utf-8")
        deadline = time.monotonic() + TIMEOUT
        changed: set[Path] = set()
        while time.monotonic() < deadline and target.resolve() not in changed:
            changed |= watcher.wait_for_changes(timeout=0.2)
        assert target.resolve() in changed
    finally:
        watcher.close()
