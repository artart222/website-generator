"""``wg check``: broken links, missing images and alt text in a built site."""

from __future__ import annotations

import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.linkcheck import check_output, format_json, format_text

from cli import build_parser, main
from tests.site_factory import make_site, page


def _write(root: Path, files: dict[str, str]) -> Path:
    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _html(body: str, head: str = "") -> str:
    return (
        f"<!doctype html>\n<html><head>{head}</head>\n<body>\n{body}\n</body></html>\n"
    )


def _rules(report) -> list[tuple[str, str, int]]:
    return [(p.rule, p.file, p.line) for p in report.problems]


def test_a_clean_site_has_no_problems(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="/about/">About</a> <a href="/blog/post/#intro">Post</a>'
                '<img src="/assets/a.png" alt="A"> <img src="/assets/a.png" alt="">'
                '<a href="mailto:a@b.c">m</a> <a href="https://other.example/x">x</a>'
                '<a href="#main">skip</a><main id="main"></main>',
                '<link rel="stylesheet" href="/styles/t.css">'
                '<link rel="canonical" href="https://nowhere.example/">',
            ),
            "about/index.html": _html('<a href="../">Home</a> <a href="/">Home</a>'),
            "blog/post/index.html": _html(
                '<h2 id="intro">Hi</h2> <a href="/blog/post">me</a>'
            ),
            "assets/a.png": "x",
            "styles/t.css": "body{}",
        },
    )
    report = check_output(out)
    assert report.problems == []
    assert report.pages == 3
    assert report.links >= 8
    assert report.exit_code() == 0
    assert report.exit_code(strict=True) == 0
    assert report.external == 1


def test_broken_links_images_and_anchors_are_errors_with_lines(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="/missing/">gone</a>\n'
                '<a href="/about/#nope">anchor</a>\n'
                '<img src="/assets/none.png" alt="x">\n'
                '<a href="#nowhere">same page</a>\n'
                '<script src="/js/app.js"></script>\n'
                '<img src="" alt="empty">'
            ),
            "about/index.html": _html("<p>About</p>"),
        },
    )
    report = check_output(out)
    found = {(p.rule, p.line) for p in report.problems if p.file == "index.html"}
    # <html><head></head>\n<body>\n puts the body at line 3
    assert found == {
        ("broken-link", 4),
        ("broken-anchor", 5),
        ("missing-image", 6),
        ("broken-anchor", 7),
        ("broken-link", 8),
        ("missing-image", 9),
    }
    assert report.errors == 6
    assert report.warnings == 0
    assert report.exit_code() == 1
    messages = {p.target: p.message for p in report.problems}
    assert messages["/missing/"] == "/missing is not in the output"
    assert 'no element with id "nope" on /about' in messages["/about/#nope"]


def test_images_without_alt_are_warnings_but_empty_alt_is_fine(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<img src="/a.png">\n<img src="/a.png" alt="">\n'
                '<img src="/a.png" role="presentation">\n<img src="/a.png" alt="ok">'
            ),
            "a.png": "x",
        },
    )
    report = check_output(out)
    assert _rules(report) == [("missing-alt", "index.html", 4)]
    assert report.errors == 0
    assert report.exit_code() == 0
    assert report.exit_code(strict=True) == 1


def test_relative_links_resolve_from_the_page_folder(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html('<a href="blog/">b</a><a href="blog/p/">p</a>'),
            "blog/index.html": _html(
                '<a href="p/">p</a> <a href="../">up</a> <a href="../nope/">x</a>'
            ),
            "blog/p/index.html": _html(
                '<a href="../../about/">a</a> <a href="../../../x">far</a>'
            ),
            "about/index.html": _html(""),
        },
    )
    report = check_output(out)
    assert _rules(report) == [
        ("broken-link", "blog/index.html", 4),
        ("broken-link", "blog/p/index.html", 4),
    ]
    assert "above the site root" in report.problems[1].message


def test_base_path_is_required_on_root_relative_urls(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="/repo/about/">ok</a> <a href="/repo">root</a>'
                ' <a href="/about/">forgot the base path</a>'
                ' <img src="/assets/a.png" alt="x">'
            ),
            "about/index.html": _html(""),
        },
    )
    report = check_output(out, base_path="/repo")
    assert [(p.rule, p.target) for p in report.problems] == [
        ("broken-link", "/about/"),
        ("missing-image", "/assets/a.png"),
    ]
    assert "site.base_path (/repo)" in report.problems[0].message


def test_urls_on_the_site_origin_are_checked_but_other_origins_are_not(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="https://example.com/about/">ok</a>'
                '<a href="https://example.com/gone/">gone</a>'
                '<a href="//cdn.example.org/x.js">cdn</a>'
                '<a href="https://example.org/gone/">other</a>'
            ),
            "about/index.html": _html(""),
        },
    )
    report = check_output(out, base_url="https://example.com")
    assert [p.target for p in report.problems] == ["https://example.com/gone/"]
    assert report.external == 2


def test_file_names_are_matched_exactly_and_percent_encoding_is_decoded(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="/Blog/">wrong case</a> <a href="/blog/%D9%85%D9%82%D8%A7%D9%84%D9%87/">fa</a>'
                ' <a href="/empty/">no index</a> <a href="/a%20b.txt">space</a>'
            ),
            "blog/مقاله/index.html": _html(""),
            "a b.txt": "x",
            "empty/other.html": _html(""),
        },
    )
    report = check_output(out)
    assert [(p.target, p.message) for p in report.problems] == [
        ("/Blog/", "/Blog is not in the output"),
        ("/empty/", "/empty/ is a folder with no index.html"),
    ]


def test_picture_sources_and_srcset_count_as_images(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<picture><source srcset="/a.webp 1x, /gone.webp 2x"><img src="/a.png" alt="x"></picture>'
                '<img src="/a.png" srcset="/a.png 1x, /gone@2x.png 2x" alt="y">'
                '<video poster="/gone-poster.png" src="/gone.mp4"></video>'
            ),
            "a.webp": "x",
            "a.png": "x",
        },
    )
    report = check_output(out)
    assert sorted((p.rule, p.target) for p in report.problems) == [
        ("broken-link", "/gone.mp4"),
        ("missing-image", "/gone-poster.png"),
        ("missing-image", "/gone.webp"),
        ("missing-image", "/gone@2x.png"),
    ]


def test_script_and_style_text_is_not_parsed_as_markup(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<script>var s = \'<a href="/nope/">x</a><img src="/n.png">\';</script>'
            )
        },
    )
    assert check_output(out).problems == []


def test_text_report_groups_by_severity_and_rule_with_a_summary(tmp_path):
    out = _write(
        tmp_path,
        {
            "index.html": _html(
                '<a href="/x/">a</a>\n<img src="/y.png">\n<a href="/z/">b</a>'
            ),
        },
    )
    text = format_text(check_output(out))
    lines = text.splitlines()
    assert lines[0] == "Errors (3)"
    assert "  Broken internal link (2)" in lines
    assert "  Missing image (1)" in lines
    assert any(line.startswith("    index.html:4:1  <a href=") for line in lines)
    assert "Warnings (1)" in lines
    assert "  Image without alt attribute (1)" in lines
    assert lines[-1].startswith("Checked 1 page, 3 internal links: 3 errors, 1 warning")
    assert "\\" not in text


def test_json_report_shape(tmp_path):
    out = _write(
        tmp_path, {"index.html": _html('<a href="/x/">a</a><img src="/a" alt="">')}
    )
    payload = json.loads(format_json(check_output(out)))
    assert payload["ok"] is False
    assert payload["summary"] == {
        "pages": 1,
        "links": 2,
        "external": 0,
        "errors": 2,
        "warnings": 0,
    }
    first = payload["problems"][0]
    assert set(first) == {
        "severity",
        "rule",
        "file",
        "line",
        "column",
        "element",
        "target",
        "message",
    }
    assert first["file"] == "index.html"


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # silence the test server
        pass


def test_external_links_are_only_requested_with_the_flag(tmp_path):
    web = _write(tmp_path / "web", {"ok.html": "hello"})
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(web)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}"
        out = _write(
            tmp_path / "out",
            {
                "index.html": _html(
                    f'<a href="{base}/ok.html">ok</a><a href="{base}/gone.html">gone</a>'
                )
            },
        )
        assert check_output(out).problems == []
        report = check_output(out, external=True, timeout=5)
    finally:
        server.shutdown()
        server.server_close()
    assert [(p.rule, p.severity, p.target) for p in report.problems] == [
        ("external-link", "warning", f"{base}/gone.html")
    ]
    assert "HTTP 404" in report.problems[0].message
    assert report.errors == 0


# -- the command ---------------------------------------------------------------------


def test_parser_has_the_check_options():
    args = build_parser().parse_args(
        ["check", "--strict", "--json", "--no-build", "--external"]
    )
    assert args.strict and args.json and args.no_build and args.external
    assert args.config == "config.yaml"


def test_wg_check_builds_and_passes_on_a_clean_site(tmp_path, monkeypatch, capsys):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[-1].startswith("Checked ")
    assert "0 errors, 0 warnings" in out


def test_wg_check_fails_on_a_broken_link_and_strict_fails_on_missing_alt(
    tmp_path, monkeypatch, capsys
):
    root = make_site(
        tmp_path / "site",
        files={
            "source/blog/first-post.md": page(
                "First Post",
                "[gone](/nowhere/) and ![pic](/assets/missing.png)",
                date="2026-01-02",
            ),
            "source/pages/about.md": page("About", '<img src="/assets/x.png">'),
        },
    )
    monkeypatch.chdir(root)
    assert main(["check", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    rules = {(p["rule"], p["file"]) for p in payload["problems"]}
    assert ("broken-link", "blog/first-post/index.html") in rules
    assert ("missing-image", "blog/first-post/index.html") in rules
    assert ("missing-alt", "about/index.html") in rules
    assert ("missing-image", "about/index.html") in rules
    assert payload["ok"] is False


def test_strict_turns_warnings_into_a_failure(tmp_path, monkeypatch, capsys):
    root = make_site(
        tmp_path / "site",
        {"build": {"asset_dirs": ["./source/assets"]}},
        files={"source/pages/about.md": page("About", '<img src="/assets/ok.png">')},
    )
    _write(root, {"source/assets/ok.png": "png"})
    monkeypatch.chdir(root)
    assert main(["check"]) == 0
    assert "1 warning" in capsys.readouterr().out
    assert main(["check", "--no-build", "--strict"]) == 1
    capsys.readouterr()
    assert main(["check", "--no-build", "--strict", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_wg_check_respects_site_base_path(tmp_path, monkeypatch, capsys):
    root = make_site(
        tmp_path / "site",
        {"site": {"base_url": "https://user.github.io/repo"}},
    )
    monkeypatch.chdir(root)
    assert main(["check"]) == 0
    capsys.readouterr()
    # An author-written absolute URL on the site origin that skips the base path.
    html = root / "output" / "index.html"
    html.write_text(
        html.read_text(encoding="utf-8").replace(
            "</body>", '<a href="/about/">x</a></body>'
        ),
        encoding="utf-8",
    )
    assert main(["check", "--no-build"]) == 1
    assert "site.base_path (/repo)" in capsys.readouterr().out


def test_wg_check_without_output_says_so(tmp_path, monkeypatch, capsys):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    assert main(["check", "--no-build"]) == 2
