"""Development HTTP server: ``site.base_path`` handling and live reload.

``wg serve`` serves the output folder under the site's base path. With
``--watch`` it also rebuilds on changes and reloads open browser tabs: every
HTML response gets a small script that listens to a Server-Sent Events stream
at ``<base_path>/__wg/livereload``; after each successful rebuild the server
sends a ``reload`` event. The script is added to responses only, never to the
built files, so ``output/`` stays deployable.
"""

from __future__ import annotations

import threading
from http.server import SimpleHTTPRequestHandler
from pathlib import Path

LIVERELOAD_PATH = "/__wg/livereload"
_SCRIPT = (
    "<script>(function(){{if(!window.EventSource)return;"
    'var s=new EventSource("{url}");'
    's.addEventListener("reload",function(){{s.close();location.reload();}});'
    "}})();</script>"
)


def livereload_script(base_path: str = "") -> str:
    return _SCRIPT.format(url=f"{base_path}{LIVERELOAD_PATH}")


def inject_livereload(html: str, base_path: str = "") -> str:
    """Insert the live-reload script before ``</body>`` (or at the end)."""
    script = livereload_script(base_path)
    index = html.lower().rfind("</body>")
    if index == -1:
        return html + script
    return html[:index] + script + html[index:]


class LiveReloadHub:
    """Counts rebuilds; SSE connections wait for the count to change."""

    def __init__(self) -> None:
        self._version = 0
        self._closed = False
        self._condition = threading.Condition()

    @property
    def version(self) -> int:
        return self._version

    def notify(self) -> None:
        with self._condition:
            self._version += 1
            self._condition.notify_all()

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    def wait(self, seen: int, timeout: float) -> int | None:
        """Wait for a version newer than ``seen``; None on timeout or close."""
        with self._condition:
            self._condition.wait_for(lambda: self._version != seen or self._closed, timeout)
            if self._closed or self._version == seen:
                return None
            return self._version


class BasePathRequestHandler(SimpleHTTPRequestHandler):
    """Static file handler that serves the site under ``site.base_path``.

    With ``base_path: /repo`` the built pages link to ``/repo/...`` (as on
    GitHub Pages), so the local server maps ``/repo/x`` to ``output/x`` and
    redirects ``/`` to ``/repo/``. With a ``livereload`` hub, HTML responses
    get the reload script and ``<base_path>/__wg/livereload`` streams events.
    """

    heartbeat_seconds = 15.0

    def __init__(
        self, *args, base_path: str = "", livereload: LiveReloadHub | None = None, **kwargs
    ) -> None:
        self.base_path = base_path
        self.livereload = livereload
        super().__init__(*args, **kwargs)

    def _strip_base_path(self) -> bool:
        if not self.base_path:
            return True
        path = self.path
        if path == self.base_path or path.startswith(self.base_path + "/"):
            self.path = path[len(self.base_path) :] or "/"
            return True
        if path in ("", "/"):
            self.send_response(302)
            self.send_header("Location", self.base_path + "/")
            self.end_headers()
            return False
        self.send_error(404, "Outside site.base_path")
        return False

    def do_GET(self) -> None:
        if not self._strip_base_path():
            return
        if self.livereload is not None:
            if self.path.split("?", 1)[0] == LIVERELOAD_PATH:
                self._stream_events()
                return
            html_file = self._html_file()
            if html_file is not None:
                self._send_html(html_file)
                return
        super().do_GET()

    def do_HEAD(self) -> None:
        if self._strip_base_path():
            super().do_HEAD()

    # -- live reload -------------------------------------------------------

    def _html_file(self) -> Path | None:
        path_only = self.path.split("?", 1)[0].split("#", 1)[0]
        if not path_only.endswith((".html", "/")) and "." in path_only.rsplit("/", 1)[-1]:
            return None
        local = Path(self.translate_path(self.path))
        if local.is_dir():
            if not path_only.endswith("/"):
                return None  # let the base class redirect to the slash URL
            local = local / "index.html"
        if local.suffix.lower() in {".html", ".htm"} and local.is_file():
            return local
        return None

    def _send_html(self, html_file: Path) -> None:
        text = html_file.read_text(encoding="utf-8", errors="replace")
        body = inject_livereload(text, self.base_path).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _stream_events(self) -> None:
        hub = self.livereload
        assert hub is not None
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        seen = hub.version
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while True:
                version = hub.wait(seen, self.heartbeat_seconds)
                if version is None:
                    if getattr(hub, "_closed", False):
                        return
                    self.wfile.write(b": ping\n\n")
                else:
                    seen = version
                    self.wfile.write(f"event: reload\ndata: {version}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    def log_message(self, format: str, *args) -> None:
        if self.path.split("?", 1)[0].endswith(LIVERELOAD_PATH):
            return
        super().log_message(format, *args)
