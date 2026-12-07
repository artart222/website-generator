"""Reading time in page context and the five bundled themes."""

from __future__ import annotations

import pytest

from tests.site_factory import THEMES_ROOT, build_site, make_site, page, read

THEMES = sorted(p.name for p in THEMES_ROOT.iterdir() if (p / "theme.yaml").exists())


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("engine", ["django", "jinja"])
@pytest.mark.parametrize(
    ("language", "body", "label"),
    [("en", "word " * 201, "2 min read"), ("fa", "واژه " * 201, "۲ دقیقه مطالعه")],
)
def test_reading_time_in_document(
    tmp_path, monkeypatch, theme, engine, language, body, label
):
    files = {
        "source/blog/first-post.md": page(
            "First Post", body, slug="first-post", date="2026-12-03"
        ),
        "source/blog/override.md": page(
            "Override",
            "Short post.",
            slug="override",
            reading_time=8,
        ),
        "source/blog/empty.md": page("Empty", slug="empty"),
    }
    root = make_site(
        tmp_path / "site",
        {
            "site": {"language": language},
            "theme": {"name": theme},
            "build": {"template_engine": engine},
        },
        files,
    )
    monkeypatch.chdir(root)
    project = build_site(root)
    entry = next(p for p in project.site.get_pages() if p.title == "First Post")
    assert entry.get_context(header="")["page_reading_time"] == 2
    article = read(root, "output/blog/first-post/index.html")
    assert f'<span class="page-reading-time">{label}</span>' in article
    assert article.index('datetime="2026-12-03"') < article.index(label)

    override = "۸ دقیقه مطالعه" if language == "fa" else "8 min read"
    assert override in read(root, "output/blog/override/index.html")
    assert 'class="page-reading-time"' not in read(root, "output/blog/empty/index.html")
    assert 'class="page-reading-time"' not in read(root, "output/about/index.html")


@pytest.mark.parametrize(
    ("html", "override", "expected"),
    [
        ("<p>Short post.</p>", None, 1),
        ("<p>" + "word " * 200 + "</p>", None, 1),
        ("<p>" + "word " * 201 + "</p>", None, 2),
        ("<p>" + "واژه " * 401 + "</p>", None, 3),
        ('<p><a title="' + "not text " * 201 + '">Read me.</a></p>', None, 1),
        ("", None, None),
        ("<p>Short.</p>", 8, 8),
        ("<p>Short.</p>", "8", 8),
        ("<p>Short.</p>", True, 1),
        ("<p>Short.</p>", 0, 1),
        ("<p>Short.</p>", 2.5, 1),
        ("<p>Short.</p>", "unknown", 1),
    ],
)
def test_estimate_uses_html_text_and_positive_integer_override(
    html, override, expected
):
    from core.page import estimate_reading_time

    assert estimate_reading_time(html, override) == expected
