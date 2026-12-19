"""File watching for ``wg watch`` and ``wg serve --watch``.

Two backends with one interface (:class:`Watcher`):

* :class:`EventWatcher` uses operating-system file events through the optional
  ``watchdog`` package (``pip install "wg-core[watch]"``): no polling, changes
  are seen at once.
* :class:`PollingWatcher` is the stdlib fallback: it compares file sizes and
  modification times every ``interval`` seconds.

Both ignore editor temp files, caches and the output folder, and both
*debounce*: a burst of saves (an editor writing several files, a ``git
checkout``) becomes one batch of changed paths, so the site is rebuilt once.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)

IGNORED_DIR_NAMES = frozenset(
    {".git", ".hg", ".svn", "__pycache__", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache", ".wg-cache"}
)
IGNORED_SUFFIXES = (".swp", ".swx", ".tmp", ".pyc", "~", ".crdownload", ".part")
IGNORED_PREFIXES = (".#", "#")
WRITE_EVENTS = frozenset({"created", "modified", "deleted", "moved", "closed"})


def is_ignored(path: Path, ignore_roots: Iterable[Path] = ()) -> bool:
    """True for editor temp files, caches, VCS folders and anything under ``ignore_roots``."""
    name = path.name
    if name.endswith(IGNORED_SUFFIXES) or name.startswith(IGNORED_PREFIXES) or name == ".DS_Store":
        return True
    if any(part in IGNORED_DIR_NAMES for part in path.parts):
        return True
    for root in ignore_roots:
        try:
            path.relative_to(root)
        except ValueError:
            continue
        return True
    return False


class Watcher(Protocol):
    def wait_for_changes(self, timeout: float | None = None) -> set[Path]:
        """Block until something changes (or ``timeout``); return the changed paths."""
        ...

    def close(self) -> None: ...


def _snapshot(paths: Iterable[Path], ignore_roots: tuple[Path, ...]) -> dict[Path, tuple[int, int]]:
    snapshot: dict[Path, tuple[int, int]] = {}
    for root in paths:
        candidates: Iterable[Path]
        if root.is_file():
            candidates = [root]
        elif root.is_dir():
            candidates = (p for p in root.rglob("*") if p.is_file())
        else:
            continue
        for path in candidates:
            if is_ignored(path, ignore_roots):
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            snapshot[path] = (stat.st_mtime_ns, stat.st_size)
    return snapshot


class PollingWatcher:
    """Stdlib watcher: compares size and mtime of every watched file."""

    backend = "polling"

    def __init__(
        self,
        paths: Iterable[Path],
        *,
        ignore: Iterable[Path] = (),
        interval: float = 0.5,
        debounce: float = 0.2,
    ) -> None:
        self.paths = [Path(p).resolve() for p in paths]
        self.ignore = tuple(Path(p).resolve() for p in ignore)
        self.interval = interval
        self.debounce = debounce
        self._last = _snapshot(self.paths, self.ignore)

    def _diff(self) -> set[Path]:
        current = _snapshot(self.paths, self.ignore)
        changed = {p for p in current.keys() | self._last.keys() if current.get(p) != self._last.get(p)}
        self._last = current
        return changed

    def wait_for_changes(self, timeout: float | None = None) -> set[Path]:
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            changed = self._diff()
            if changed:
                # Debounce: keep collecting until the tree is quiet.
                while True:
                    time.sleep(self.debounce)
                    more = self._diff()
                    if not more:
                        return changed
                    changed |= more
            if deadline is not None and time.monotonic() >= deadline:
                return set()
            time.sleep(self.interval)

    def close(self) -> None:
        return None


class EventWatcher:
    """Operating-system file events through ``watchdog`` (optional dependency)."""

    backend = "events"

    def __init__(
        self, paths: Iterable[Path], *, ignore: Iterable[Path] = (), debounce: float = 0.2
    ) -> None:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        self.paths = [Path(p).resolve() for p in paths]
        self.ignore = tuple(Path(p).resolve() for p in ignore)
        self.debounce = debounce
        self._changed: set[Path] = set()
        self._lock = threading.Lock()
        self._event = threading.Event()
        watcher = self

        class _Handler(FileSystemEventHandler):
            def on_any_event(self, event) -> None:  # type: ignore[no-untyped-def]
                # Reading a file (the build does) raises "opened" and
                # "closed_no_write" events on Linux; only writes count.
                if event.event_type not in WRITE_EVENTS:
                    return
                if getattr(event, "is_directory", False) and event.event_type == "modified":
                    return
                for raw in (getattr(event, "src_path", ""), getattr(event, "dest_path", "")):
                    if raw:
                        watcher._record(Path(os.fsdecode(raw)))

        self._observer = Observer()
        handler = _Handler()
        watched_dirs: set[Path] = set()
        self._files: set[Path] = set()
        for path in self.paths:
            if path.is_file() or (not path.exists() and path.parent.is_dir()):
                # A missing file (e.g. theme.settings.yaml not written yet) is
                # watched through its folder so creating it triggers a rebuild.
                self._files.add(path)
                directory = path.parent
                recursive = False
            elif path.is_dir():
                directory = path
                recursive = True
            else:
                continue
            if directory in watched_dirs:
                continue
            watched_dirs.add(directory)
            self._observer.schedule(handler, str(directory), recursive=recursive)
        self._observer.start()

    def _record(self, path: Path) -> None:
        resolved = path.resolve()  # also resolves symlinked parents of deleted files
        if is_ignored(resolved, self.ignore):
            return
        inside = any(
            resolved == root or root in resolved.parents for root in self.paths if root not in self._files
        )
        if not inside and resolved not in self._files:
            return
        with self._lock:
            self._changed.add(resolved)
        self._event.set()

    def wait_for_changes(self, timeout: float | None = None) -> set[Path]:
        if not self._event.wait(timeout):
            return set()
        # Debounce: wait until no new event arrives for ``debounce`` seconds.
        while True:
            self._event.clear()
            if not self._event.wait(self.debounce):
                break
        with self._lock:
            changed, self._changed = self._changed, set()
        return changed

    def close(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=5)


def watchdog_available() -> bool:
    try:
        import watchdog.observers  # noqa: F401
    except ImportError:
        return False
    return True


def create_watcher(
    paths: Iterable[Path],
    *,
    ignore: Iterable[Path] = (),
    interval: float = 0.5,
    force_polling: bool = False,
) -> PollingWatcher | EventWatcher:
    """An :class:`EventWatcher` when ``watchdog`` is installed, else a :class:`PollingWatcher`."""
    paths = list(paths)
    ignore = list(ignore)
    if not force_polling and watchdog_available():
        try:
            return EventWatcher(paths, ignore=ignore)
        except Exception:
            logger.warning("File events are unavailable; falling back to polling.", exc_info=True)
    return PollingWatcher(paths, ignore=ignore, interval=interval)


def run_watch_loop(
    watcher: Watcher,
    rebuild: Callable[[set[Path]], None],
    *,
    stop: threading.Event | None = None,
    poll_timeout: float = 0.5,
) -> int:
    """Call ``rebuild(changed)`` after every batch of changes until ``stop`` is set.

    A failing rebuild is logged and the loop keeps watching, so a typo in a
    template does not end the session. Returns the number of rebuilds.
    """
    stop = stop or threading.Event()
    rebuilds = 0
    while not stop.is_set():
        changed = watcher.wait_for_changes(timeout=poll_timeout)
        if not changed or stop.is_set():
            continue
        names = ", ".join(sorted(p.name for p in changed)[:5])
        logger.info("Changed: %s%s", names, " ..." if len(changed) > 5 else "")
        try:
            rebuild(changed)
        except Exception:
            logger.exception("Rebuild failed; fix the error and save again.")
            continue
        rebuilds += 1
    return rebuilds
