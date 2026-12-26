"""Links and images must never keep a script-capable URL.

Python-Markdown passes destinations through unchanged, and browsers drop
ASCII whitespace and control characters inside a URL scheme before reading
it (``java\\tscript:``, a leading ``\\x01``), as in Hugo's
GHSA-cr4m-55q6-j7x8. These tests render links and images with
``javascript:``, ``vbscript:`` and ``data:text/html`` disguised that way and
check that none survives as a live ``href`` or ``src``.
"""

from __future__ import annotations

from html.parser import HTMLParser

import pytest
from core.safe_urls import (
    _may_contain_dangerous_url,
    is_dangerous_url,
    neutralize_dangerous_urls,
)
from processor.factory import create_content_processor

from tests.site_factory import build_site, make_site, page, read

SCHEMES = {
    "javascript": "javascript:alert(1)",
    "vbscript": "vbscript:msgbox(1)",
    "data-html": "data:text/html,<script>alert(1)</script>",
}


def _disguises(url: str) -> dict[str, str]:
    scheme, rest = url.split(":", 1)
    variants = {
        "plain": url,
        "upper": url.upper(),
        "mixed-case": "".join(
            c.upper() if i % 2 else c for i, c in enumerate(scheme)
        )
        + ":"
        + rest,
        "leading-space": "   " + url,
        "leading-tab": "\t" + url,
        "leading-newline": "\n" + url,
        "tab-inside": scheme[:2] + "\t" + scheme[2:] + ":" + rest,
        "newline-inside": scheme[:3] + "\n" + scheme[3:] + ":" + rest,
        "cr-inside": scheme[:1] + "\r" + scheme[1:] + ":" + rest,
        "entity-colon": scheme + "&#58;" + rest,
        "entity-letter": "&#" + str(ord(scheme[0])) + ";" + scheme[1:] + ":" + rest,
    }
    for code in range(0x20):
        char = chr(code)
        variants[f"leading-{code:02x}"] = char + url
        variants[f"inside-{code:02x}"] = scheme[:2] + char + scheme[2:] + ":" + rest
    return variants


CASES = [
    (f"{scheme_name}/{variant_name}", variant)
    for scheme_name, url in SCHEMES.items()
    for variant_name, variant in _disguises(url).items()
]
CASE_IDS = [name for name, _ in CASES]
CASE_URLS = [url for _, url in CASES]


class _UrlCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is not None and name.lower() in {"href", "src", "action", "poster"}:
                self.urls.append(value)

    handle_startendtag = handle_starttag


def live_dangerous_urls(html: str) -> list[str]:
    collector = _UrlCollector()
    collector.feed(html)
    collector.close()
    return [url for url in collector.urls if is_dangerous_url(url)]


def _markdown_forms(url: str) -> list[str]:
    return [
        f"[click](<{url}>)",
        f"![picture](<{url}>)",
        f"[ref][r]\n\n[r]: <{url}>",
        f'<a href="{url}">raw link</a>',
        f"<a href='{url}'>raw single quotes</a>",
        f'<img src="{url}" alt="raw image">',
    ]


SAFE = [
    "https://example.com/a?b=c",
    "http://example.com/",
    "/about/",
    "../about/",
    "#section",
    "mailto:a@example.com",
    "tel:+98210000",
    "data:image/png;base64,AAAA",
    "data:image/svg+xml,%3Csvg%3E",
]


class TestMarkdownRendering:
    @pytest.mark.parametrize("url", CASE_URLS, ids=CASE_IDS)
    def test_disguised_dangerous_urls_are_neutralized(self, url):
        processor = create_content_processor("md")
        for source in _markdown_forms(url):
            html = processor.process(source)
            assert live_dangerous_urls(html) == [], (source, html)

    @pytest.mark.parametrize("url", SAFE)
    def test_safe_urls_are_kept(self, url):
        processor = create_content_processor("md")
        html = processor.process(f"[ok](<{url}>) ![pic](<{url}>)")
        assert f'href="{url}"' in html
        assert f'src="{url}"' in html


class TestHelper:
    def test_returns_input_when_nothing_is_dangerous(self):
        html = '<p class="x">a  b</p>\n<a href="/x/">x</a>'
        assert neutralize_dangerous_urls(html) is html

    def test_object_data_is_checked(self):
        html = '<object data="java\x01script:alert(1)"></object>'
        assert 'data="#"' in neutralize_dangerous_urls(html)

    def test_unquoted_attribute(self):
        assert neutralize_dangerous_urls("<a href=javascript:alert(1)>x</a>") == (
            "<a href=#>x</a>"
        )


def test_built_site_has_no_live_dangerous_urls(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    blocks = [
        {
            "type": "hero",
            "content": {
                "title": "Hero",
                "actions": [{"label": "Go", "url": "java\tscript:alert(1)"}],
            },
        },
        {
            "type": "cta",
            "content": {
                "title": "CTA",
                "action": {"label": "Go", "url": "\x01javascript:alert(1)"},
            },
        },
        {
            "type": "feature_grid",
            "items": [{"title": "Card", "url": "VBScript:msgbox(1)"}],
        },
        {
            "type": "gallery",
            "items": [{"title": "Pic", "image": " javascript:alert(1)"}],
        },
        {
            "type": "rich_text",
            "content": {"html": '<a href="java\x02script:alert(1)">rich</a>'},
        },
    ]
    body = "\n\n".join(
        form for _, url in CASES for form in _markdown_forms(url)
    )
    body += "\n\n[safe](https://example.com/) ![ok](/assets/a.png)\n"
    root = make_site(
        tmp_path,
        files={
            "source/pages/attack.md": page("Attack", body, blocks=blocks),
        },
    )
    build_site(root)
    html = read(root, "output/attack/index.html")
    assert live_dangerous_urls(html) == []
    assert 'href="https://example.com/"' in html
    for path in (root / "output").rglob("*.html"):
        assert live_dangerous_urls(path.read_text(encoding="utf-8")) == [], path


class TestPrefilter:
    """The sanitizer skips parsing only when no URL can be dangerous."""

    def test_plain_page_without_dangerous_tokens_skips_the_parser(self):
        html = '<a href="/blog/">Blog</a> <img src="/assets/a.png" alt="">'
        assert _may_contain_dangerous_url(html) is False
        assert neutralize_dangerous_urls(html) is html

    @pytest.mark.parametrize(
        "html",
        [
            '<a href="javascript:alert(1)">x</a>',
            '<a href="JAVA\tSCRIPT:alert(1)">x</a>',
            '<a href="\x01vbscript:x">x</a>',
            '<a href="vb\nscript:x">x</a>',
            '<object data="data:text/html,x"></object>',
            '<a href="java&#115;cript:alert(1)">x</a>',
            '<a href="javascript&colon;alert(1)">x</a>',
            '<a href="/x/?a=1&amp;b=2">safe link with an entity</a>',
        ],
    )
    def test_possible_dangerous_urls_still_reach_the_parser(self, html):
        assert _may_contain_dangerous_url(html) is True

    @pytest.mark.parametrize(
        ("html", "expected"),
        [
            ('<a href="JAVA\tSCRIPT:alert(1)">x</a>', '<a href="#">x</a>'),
            ('<a href="java&#115;cript:alert(1)">x</a>', '<a href="#">x</a>'),
            ('<a href="/x/?a=1&amp;b=2">ok</a>', '<a href="/x/?a=1&amp;b=2">ok</a>'),
        ],
    )
    def test_prefilter_keeps_sanitizer_results(self, html, expected):
        assert neutralize_dangerous_urls(html) == expected
