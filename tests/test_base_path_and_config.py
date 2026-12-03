"""Phase 1.7: config cleanup, paths relative to the config file, site.base_path."""

from __future__ import annotations

import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
from core.config import Config
from core.urls import (
    absolute_url,
    base_path_from_config,
    normalize_base_path,
    rewrite_root_relative_urls,
    with_base_path,
)

from tests.site_factory import build_site, make_site, read


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("/", ""),
        ("repo", "/repo"),
        ("/repo/", "/repo"),
        ("/a/b/", "/a/b"),
        ("https://user.github.io/repo/", "/repo"),
    ],
)
def test_normalize_base_path(raw, expected):
    assert normalize_base_path(raw) == expected


def test_base_path_defaults_to_the_path_of_base_url():
    config = Config()
    config.settings["site"]["base_url"] = "https://user.github.io/repo"
    assert base_path_from_config(config) == "/repo"
    config.settings["site"]["base_path"] = "/other/"
    assert base_path_from_config(config) == "/other"


def test_url_helpers():
    assert with_base_path("/x/", "/repo") == "/repo/x/"
    assert with_base_path("//cdn.example/x", "/repo") == "//cdn.example/x"
    assert with_base_path("https://a.b/x", "/repo") == "https://a.b/x"
    assert with_base_path("x.png", "/repo") == "x.png"
    assert absolute_url("https://user.github.io/repo", "/repo/x/") == (
        "https://user.github.io/repo/x/"
    )
    html = '<a href="/a/">a</a><img src=\'/b.png\'><a href="//c/">c</a><a href="d">d</a>'
    assert rewrite_root_relative_urls(html, "/repo") == (
        '<a href="/repo/a/">a</a><img src=\'/repo/b.png\'>'
        '<a href="//c/">c</a><a href="d">d</a>'
    )


def test_config_load_accepts_str_and_path(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("version: 2\nsite:\n  name: S\n", encoding="utf-8")
    for value in (str(config_file), config_file):
        config = Config()
        config.load(value)
        assert config.get("site.name") == "S"
        assert config.project_root == tmp_path.resolve()


def test_config_has_no_parallel_typed_schema():
    assert not hasattr(Config(), "schema")


def test_relative_paths_are_relative_to_the_config_file(tmp_path, monkeypatch):
    site = make_site(tmp_path / "site")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    build_site(site)

    assert (site / "output" / "index.html").is_file()
    assert (site / "output" / "blog" / "first-post" / "index.html").is_file()
    assert (site / "output" / "styles" / "theme.css").is_file()
    assert not (elsewhere / "output").exists()


def test_base_path_prefixes_every_root_relative_url(tmp_path, monkeypatch):
    site = make_site(
        tmp_path / "site",
        {"site": {"base_url": "https://user.github.io", "base_path": "/repo/"}},
    )
    monkeypatch.chdir(site)
    build_site(site)

    home = read(site, "output/index.html")
    post = read(site, "output/blog/first-post/index.html")
    blog_index = read(site, "output/blog/index.html")
    sitemap = read(site, "output/sitemap.xml")

    # Files are still written at the root of the output folder.
    assert (site / "output" / "blog" / "first-post" / "index.html").is_file()
    # Stylesheets, brand link, navigation, canonical URL.
    assert 'href="/repo/styles/theme.css"' in home
    assert 'href="/repo/"' in home
    assert 'href="/repo/blog/"' in home
    assert 'href="/repo/about/"' in home
    assert 'href="https://user.github.io/repo/blog/first-post/"' in post
    # Author-written Markdown link.
    assert 'href="/repo/about/"' in post
    # Collection index links.
    assert "/repo/blog/first-post/" in blog_index
    assert "<loc>https://user.github.io/repo/blog/first-post/</loc>" in sitemap
    for html in (home, post, blog_index):
        assert 'href="/styles/' not in html


def test_base_path_from_base_url_alone(tmp_path, monkeypatch):
    site = make_site(tmp_path / "site", {"site": {"base_url": "https://u.github.io/proj"}})
    monkeypatch.chdir(site)
    build_site(site)
    post = read(site, "output/blog/first-post/index.html")
    assert 'href="https://u.github.io/proj/blog/first-post/"' in post
    assert 'href="/proj/styles/theme.css"' in post


def test_serve_handler_maps_the_base_path(tmp_path):
    from core.devserver import BasePathRequestHandler

    (tmp_path / "index.html").write_text("home", encoding="utf-8")
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "index.html").write_text("page a", encoding="utf-8")

    handler = partial(BasePathRequestHandler, directory=str(tmp_path), base_path="/repo")
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        assert opener.open(f"{base}/repo/a/").read() == b"page a"
        assert opener.open(f"{base}/repo/").read() == b"home"
        with pytest.raises(urllib.error.HTTPError) as redirect:
            opener.open(f"{base}/")
        assert redirect.value.code == 302
        assert redirect.value.headers["Location"] == "/repo/"
        with pytest.raises(urllib.error.HTTPError) as outside:
            opener.open(f"{base}/a/")
        assert outside.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_config_paths_resolve_against_project_root(tmp_path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text("version: 2\n", encoding="utf-8")
    config = Config()
    config.load(config_file)
    assert config.resolve_path("source") == tmp_path.resolve() / "source"
    # A real absolute path (tmp_path), not POSIX-only "/abs": on Windows
    # Path("/abs") has no drive, so is_absolute() is False and join()
    # would produce "C:/abs".
    absolute = (tmp_path / "abs").resolve()
    assert config.resolve_path(absolute) == absolute
    assert config.resolve_path(str(absolute)) == absolute
