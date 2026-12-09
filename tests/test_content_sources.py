"""Phase 5: collections filled from an external CMS through a content source."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from tests.site_factory import build_site, make_site, read

POSTS = {
    "data": {
        "posts": [
            {
                "uuid": "a1",
                "headline": "Hello from the CMS",
                "content": "Some **bold** text and a [link](/about/).",
                "slug": "hello-cms",
                "published": "2026-03-01",
                "labels": ["news"],
                "author": {"name": "Sara"},
            },
            {
                "uuid": "b2",
                "headline": "سلام",
                "content": "<p>متن <strong>HTML</strong></p>",
                "slug": "salam",
                "published": "2026-03-02",
            },
            {
                "uuid": "c3",
                "headline": "Draft",
                "content": "x",
                "slug": "draft",
                "draft": True,
            },
        ]
    }
}

SOURCE = {
    "type": "json",
    "path": "./cms/posts.json",
    "items": "data.posts",
    "fields": {
        "id": "uuid",
        "title": "headline",
        "body": "content",
        "date": "published",
        "tags": "labels",
        "author": "author.name",
    },
}


def _news(source: dict) -> dict:
    return {
        "content": {
            "collections": {
                "news": {
                    "source": source,
                    "type": "blog",
                    "route": {"prefix": "news"},
                    "layout": "document",
                }
            }
        }
    }


def _site(tmp_path: Path, source: dict | None = None, data: object = POSTS) -> Path:
    root = make_site(tmp_path / "site", _news(source or SOURCE))
    (root / "cms").mkdir()
    (root / "cms" / "posts.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    return root


def test_a_json_file_becomes_pages(tmp_path, monkeypatch):
    root = _site(tmp_path)
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/news/hello-cms/index.html")
    assert "Hello from the CMS" in html
    assert "<strong>bold</strong>" in html
    assert 'href="/about/"' in html
    assert not (root / "output/news/draft").exists()
    index = json.loads(read(root, "output/search-index.json"))
    hello = next(
        entry for entry in index["pages"] if entry["t"] == "Hello from the CMS"
    )
    assert hello["u"] == "/news/hello-cms/" and hello["k"] == ["news"]


def test_markdown_and_html_formats(tmp_path, monkeypatch):
    root = _site(tmp_path, {**SOURCE, "format": "html"})
    monkeypatch.chdir(root)
    build_site(root)
    assert "<p>متن <strong>HTML</strong></p>" in read(
        root, "output/news/salam/index.html"
    )
    # html is inserted as is: Markdown syntax stays text
    assert "**bold**" in read(root, "output/news/hello-cms/index.html")


def test_extra_fields_and_mapped_metadata(tmp_path):
    from core.content_sources import JsonContentSource

    root = _site(tmp_path)
    documents = JsonContentSource(root).documents({**SOURCE, "extra_fields": True})
    first = documents[0]
    assert first["id"] == "a1" and first["format"] == "markdown"
    assert first["metadata"]["title"] == "Hello from the CMS"
    assert first["metadata"]["author"] == "Sara"
    assert first["metadata"]["date"] == "2026-03-01"
    assert "headline" not in first["metadata"] and "content" not in first["metadata"]
    assert "uuid" not in first["metadata"]


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer s3cret":
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(POSTS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def cms_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/posts.json"
    server.shutdown()
    server.server_close()


def test_http_source_sends_the_token_from_the_environment(
    tmp_path, monkeypatch, cms_url
):
    monkeypatch.setenv("CMS_TOKEN_HEADER", "Bearer s3cret")
    source = {
        **SOURCE,
        "path": None,
        "url": cms_url,
        "headers_env": {"Authorization": "CMS_TOKEN_HEADER"},
    }
    root = _site(tmp_path, source)
    config_text = read(root, "config.yaml")
    assert "s3cret" not in config_text  # the secret only lives in the environment
    monkeypatch.chdir(root)
    build_site(root)
    assert (root / "output/news/hello-cms/index.html").is_file()


def test_http_errors_fail_the_build_or_warn(tmp_path, monkeypatch, cms_url):
    from core.errors import BuildError

    monkeypatch.setenv("CMS_TOKEN_HEADER", "Bearer wrong")
    source = {
        **SOURCE,
        "path": None,
        "url": cms_url,
        "headers_env": {"Authorization": "CMS_TOKEN_HEADER"},
    }
    root = _site(tmp_path, source)
    monkeypatch.chdir(root)
    with pytest.raises(BuildError, match="401"):
        build_site(root)

    root2 = _site(tmp_path / "two", {**source, "on_error": "warn"})
    monkeypatch.chdir(root2)
    build_site(root2)
    assert not (root2 / "output/news/hello-cms").exists()
    assert (root2 / "output/about/index.html").is_file()


@pytest.mark.parametrize(
    ("source", "data", "message"),
    [
        ({"type": "nope"}, POSTS, "Unknown content source type 'nope'"),
        ({"type": "json"}, POSTS, "exactly one of source.url or source.path"),
        ({**SOURCE, "items": "data"}, POSTS, "is not a list"),
        ({**SOURCE, "url": "file:///etc/passwd", "path": None}, POSTS, "http"),
        (
            SOURCE,
            {"data": {"posts": [{"uuid": "x"}, {"uuid": "x"}]}},
            "duplicate document id",
        ),
        (
            {
                **SOURCE,
                "headers_env": {"Authorization": "WG_TEST_UNSET_VAR"},
                "url": "https://x",
                "path": None,
            },
            POSTS,
            "WG_TEST_UNSET_VAR",
        ),
        ({**SOURCE, "format": "rst"}, POSTS, "markdown or html"),
    ],
)
def test_bad_sources_stop_the_build_with_a_clear_message(
    tmp_path, monkeypatch, source, data, message
):
    from core.errors import BuildError

    monkeypatch.delenv("WG_TEST_UNSET_VAR", raising=False)
    root = _site(tmp_path, source, data)
    monkeypatch.chdir(root)
    with pytest.raises(BuildError, match=message):
        build_site(root)


class FolderSource:
    """A custom source: one document per ``*.txt`` in a folder."""

    def documents(self, settings):
        folder = Path(settings["folder"])
        return [
            {
                "id": path.stem,
                "body": path.read_text(),
                "metadata": {"title": path.stem.title()},
            }
            for path in sorted(folder.glob("*.txt"))
        ]


class FolderExtension:
    def register_content_sources(self, registry):
        registry.register("folder", FolderSource)


def test_extensions_register_their_own_sources(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        _news({"type": "folder", "folder": str(tmp_path / "texts")}),
    )
    (tmp_path / "texts").mkdir()
    (tmp_path / "texts" / "first.txt").write_text(
        "# From a folder\n\nHi.", encoding="utf-8"
    )
    import yaml

    config = yaml.safe_load(read(root, "config.yaml"))
    config["extensions"]["enabled"].append("tests.test_content_sources:FolderExtension")
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/news/first/index.html")
    assert "From a folder" in html


def test_the_port_is_a_protocol():
    from core.content_sources import JsonContentSource
    from wg_contracts.ports import ContentSourcePort

    assert isinstance(JsonContentSource(), ContentSourcePort)
    assert isinstance(FolderSource(), ContentSourcePort)


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../outside.json",
        "cms/../../outside.json",
        "/etc/passwd",
        "C:\\\\Windows\\\\secret.txt",
        "\\\\\\\\server\\\\share\\\\secret.txt",
    ],
)
def test_json_source_rejects_unsafe_paths(tmp_path, unsafe_path):
    from core.content_sources import ContentSourceError, read_json

    with pytest.raises(ContentSourceError, match="source.path"):
        read_json({"path": unsafe_path}, tmp_path)
