"""Phase 2.4: event-based watcher, debounced rebuilds and live reload."""

from __future__ import annotations

import http.client
import os
import sys
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from core.devserver import (
    LIVERELOAD_PATH,
    BasePathRequestHandler,
    LiveReloadHub,
    inject_livereload,
)
from core.watcher import (
    PollingWatcher,
    create_watcher,
    is_ignored,
    run_watch_loop,
    watchdog_available,
)

from tests.site_factory import make_site


def _touch(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    # Make the change visible even on file systems with coarse timestamps.
    stamp = time.time() + 5
    os.utime(path, (stamp, stamp))


def test_ignored_paths(tmp_path):
    out = tmp_path / "output"
    assert is_ignored(tmp_path / "a.md.swp")
    assert is_ignored(tmp_path / ".#a.md")
    assert is_ignored(tmp_path / "x~")
    assert is_ignored(tmp_path / "__pycache__" / "m.pyc")
    assert is_ignored(out / "index.html", [out])
    assert not is_ignored(tmp_path / "source" / "a.md", [out])


def test_polling_watcher_sees_create_modify_delete_once(tmp_path):
    src = tmp_path / "source"
    src.mkdir()
    page = src / "a.md"
    page.write_text("one", encoding="utf-8")
    (src / "out").mkdir()
    watcher = PollingWatcher([src], ignore=[src / "out"], interval=0.01, debounce=0.01)

    assert watcher.wait_for_changes(timeout=0.05) == set()

    _touch(page, "two")
    (src / "b.md").write_text("new", encoding="utf-8")
    (src / "out" / "index.html").write_text("ignored", encoding="utf-8")
    (src / "c.md.swp").write_text("ignored", encoding="utf-8")
    changed = watcher.wait_for_changes(timeout=2)
    assert {p.name for p in changed} == {"a.md", "b.md"}

    page.unlink()
    assert {p.name for p in watcher.wait_for_changes(timeout=2)} == {"a.md"}


@pytest.mark.skipif(not watchdog_available(), reason="watchdog is not installed")
def test_event_watcher_reports_writes_not_reads(tmp_path):
    src = tmp_path / "source"
    src.mkdir()
    page = src / "a.md"
    page.write_text("one", encoding="utf-8")
    watcher = create_watcher([src])
    try:
        assert watcher.backend == "events"
        watcher.wait_for_changes(timeout=0.3)  # drain anything from setting up
        if sys.platform.startswith("linux"):
            # inotify reports opens and reads; they must not count as changes.
            page.read_text(encoding="utf-8")
            assert watcher.wait_for_changes(timeout=0.5) == set()
        page.write_text("two", encoding="utf-8")
        changed = watcher.wait_for_changes(timeout=5)
        assert page.resolve() in changed
    finally:
        watcher.close()


def test_create_watcher_can_force_polling(tmp_path):
    watcher = create_watcher([tmp_path], force_polling=True)
    assert watcher.backend == "polling"
    watcher.close()


class _ScriptedWatcher:
    def __init__(self, batches, stop):
        self.batches = list(batches)
        self.stop = stop

    def wait_for_changes(self, timeout=None):
        if not self.batches:
            self.stop.set()
            return set()
        return self.batches.pop(0)

    def close(self):
        return None


def test_watch_loop_rebuilds_per_batch_and_survives_errors():
    stop = threading.Event()
    batches = [{Path("a.md")}, set(), {Path("bad.html")}, {Path("b.md"), Path("c.md")}]
    seen: list[set[Path]] = []

    def rebuild(changed):
        seen.append(changed)
        if Path("bad.html") in changed:
            raise RuntimeError("template error")

    rebuilds = run_watch_loop(_ScriptedWatcher(batches, stop), rebuild, stop=stop)
    assert rebuilds == 2
    assert seen == [{Path("a.md")}, {Path("bad.html")}, {Path("b.md"), Path("c.md")}]


def test_inject_livereload():
    html = "<html><body><p>x</p></body></html>"
    injected = inject_livereload(html, "/repo")
    assert injected.index("EventSource") < injected.index("</body>")
    assert f'"/repo{LIVERELOAD_PATH}"' in injected
    assert inject_livereload("<p>no body</p>").startswith("<p>no body</p><script>")


def test_hub_wait_and_close():
    hub = LiveReloadHub()
    assert hub.wait(0, timeout=0.01) is None
    threading.Timer(0.05, hub.notify).start()
    assert hub.wait(0, timeout=2) == 1
    hub.close()
    assert hub.wait(1, timeout=2) is None


@pytest.fixture
def reload_server(tmp_path):
    root = tmp_path / "out"
    (root / "about").mkdir(parents=True)
    (root / "about" / "index.html").write_text(
        "<html><body>About</body></html>", encoding="utf-8"
    )
    (root / "style.css").write_text("body{}", encoding="utf-8")
    hub = LiveReloadHub()
    handler = partial(
        BasePathRequestHandler, directory=str(root), base_path="/repo", livereload=hub
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_port, hub, root
    hub.close()
    server.shutdown()
    server.server_close()


def _get(port, path, timeout=5.0):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    conn.request("GET", path)
    return conn, conn.getresponse()


def test_server_injects_script_into_html_only(reload_server):
    port, _hub, root = reload_server
    conn, response = _get(port, "/repo/about/")
    body = response.read().decode("utf-8")
    conn.close()
    assert response.status == 200
    assert "EventSource" in body and body.index("EventSource") < body.index("</body>")
    assert "EventSource" not in (root / "about" / "index.html").read_text(encoding="utf-8")

    conn, response = _get(port, "/repo/style.css")
    assert response.read() == b"body{}"
    conn.close()


def test_server_streams_a_reload_event_after_a_rebuild(reload_server):
    port, hub, _root = reload_server
    conn, response = _get(port, f"/repo{LIVERELOAD_PATH}")
    assert response.status == 200
    assert response.getheader("Content-Type") == "text/event-stream"
    assert response.readline() == b": connected\n"
    response.readline()
    threading.Timer(0.1, hub.notify).start()
    assert response.readline() == b"event: reload\n"
    assert response.readline() == b"data: 1\n"
    conn.close()


def test_collect_watch_paths_covers_build_inputs(tmp_path, monkeypatch):
    from core.bootstrap import bootstrap

    from cli import _collect_watch_paths

    root = make_site(tmp_path / "site", files={"locales/fa.json": "{}"})
    (root / "theme.settings.yaml").write_text("tokens: {}\n", encoding="utf-8")
    monkeypatch.chdir(root)
    config = bootstrap(str(root / "config.yaml"))
    paths = {p.relative_to(root.resolve()).as_posix() for p in _collect_watch_paths(config, root / "config.yaml")}
    assert {"config.yaml", "source", "themes/minimal-blog", "locales", "theme.settings.yaml"} <= paths
    # Collection folders inside source/ are covered by source/ itself.
    assert "source/blog" not in paths
