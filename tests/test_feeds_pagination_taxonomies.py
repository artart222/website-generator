"""Phase 1.8: RSS/Atom feeds, pagination, tag and category pages."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from tests.site_factory import base_config, build_site, make_site, page, read

ATOM = "{http://www.w3.org/2005/Atom}"
PLUGINS = [*base_config()["extensions"]["enabled"], "TaxonomyPlugin", "FeedPlugin"]


def _posts(count: int) -> dict[str, str]:
    return {
        f"source/blog/post-{n}.md": page(
            f"Post {n}",
            f"Body {n}.",
            date=f"2026-01-{n:02d}",
            summary=f"Summary {n}",
            tags=["Python", "طراحی"] if n % 2 else ["Python"],
            categories=["Notes"],
        )
        for n in range(1, count + 1)
    }


def _build(tmp_path, monkeypatch, overrides=None, files=None):
    config = {"extensions": {"enabled": PLUGINS}}
    for key, value in (overrides or {}).items():
        config[key] = value
    root = make_site(tmp_path / "site", config, files)
    monkeypatch.chdir(root)
    build_site(root)
    return root


# -- pagination ------------------------------------------------------------------


def test_collection_index_is_paginated(tmp_path, monkeypatch):
    overrides = {"content": {"collections": {"blog": {"index": {"per_page": 2}}}}}
    root = _build(tmp_path, monkeypatch, overrides, _posts(5))
    first = read(root, "output/blog/index.html")
    second = read(root, "output/blog/page/2/index.html")
    third = read(root, "output/blog/page/3/index.html")
    assert not (root / "output/blog/page/4").exists()
    # 6 posts (5 + the default first-post) newest first, two per page
    assert first.index("Post 5") < first.index("Post 4")
    assert "Post 3" not in first and "Post 3" in second
    assert "rel='next' href='/blog/page/2/'" in first and "rel='prev'" not in first
    assert "rel='prev' href='/blog/'" in second and "rel='next' href='/blog/page/3/'" in second
    assert "Page 3 of 3" in third and "rel='next'" not in third


def test_pagination_off_and_persian_labels(tmp_path, monkeypatch):
    overrides = {
        "site": {"language": "fa"},
        "content": {"collections": {"blog": {"index": {"per_page": 0}}}},
    }
    root = _build(tmp_path, monkeypatch, overrides, _posts(12))
    assert not (root / "output/blog/page").exists()
    paged = _build(
        tmp_path / "paged", monkeypatch, {"site": {"language": "fa"}}, _posts(12)
    )
    html = read(paged, "output/blog/index.html")
    assert "صفحهٔ ۱ از ۲" in html and "نوشته‌های قدیمی‌تر" in html


def test_same_day_posts_have_a_stable_order(tmp_path, monkeypatch):
    files = {
        f"source/blog/{name}.md": page(name.title(), date="2026-02-02")
        for name in ("charlie", "alpha", "bravo")
    }
    root = _build(tmp_path, monkeypatch, files=files)
    html = read(root, "output/blog/index.html")
    assert html.index("Alpha") < html.index("Bravo") < html.index("Charlie")


# -- taxonomies ------------------------------------------------------------------


def test_tag_and_category_pages(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, files=_posts(3))
    python = read(root, "output/tags/python/index.html")
    assert "Tag: Python" in python
    assert all(f"Post {n}" in python for n in (1, 2, 3))
    persian = read(root, "output/tags/طراحی/index.html")
    assert "Post 1" in persian and "Post 3" in persian and "Post 2" not in persian
    overview = read(root, "output/tags/index.html")
    assert "href='/tags/python/'" in overview and "3 posts" in overview
    assert "Category: Notes" in read(root, "output/categories/notes/index.html")
    post = read(root, "output/blog/post-1/index.html")
    assert 'href="/tags/python/" rel="tag"' in post
    assert 'href="/categories/notes/"' in post


def test_taxonomies_can_be_disabled_and_skip_drafts(tmp_path, monkeypatch):
    files = {
        "source/blog/draft.md": page("Draft", draft=True, tags=["Secret"]),
        **_posts(1),
    }
    root = _build(
        tmp_path, monkeypatch, {"taxonomies": {"categories": {"enabled": False}}}, files
    )
    assert not (root / "output/categories").exists()
    assert not (root / "output/tags/secret").exists()
    assert (root / "output/tags/python/index.html").exists()


def test_persian_tag_pages(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, {"site": {"language": "fa"}}, _posts(1))
    assert "برچسب: طراحی" in read(root, "output/tags/طراحی/index.html")
    assert "۱ نوشته" in read(root, "output/tags/index.html")


# -- feeds -----------------------------------------------------------------------


def test_rss_and_atom_feeds(tmp_path, monkeypatch):
    files = {**_posts(3), "source/blog/undated.md": page("Undated")}
    root = _build(tmp_path, monkeypatch, files=files)

    rss = ET.fromstring(read(root, "output/feed.xml"))
    items = rss.findall("channel/item")
    assert [i.findtext("title") for i in items] == ["Post 3", "First Post", "Post 2", "Post 1"]  # same-day: by title
    assert items[0].findtext("link") == "https://example.com/blog/post-3/"
    assert items[0].findtext("pubDate") == "Sat, 03 Jan 2026 00:00:00 +0000"
    assert items[0].findtext("description") == "Summary 3"
    assert rss.findtext("channel/lastBuildDate") == "Sat, 03 Jan 2026 00:00:00 +0000"
    assert "Undated" not in read(root, "output/feed.xml")

    atom = ET.fromstring(read(root, "output/atom.xml"))
    assert atom.tag == f"{ATOM}feed"
    entries = atom.findall(f"{ATOM}entry")
    assert entries[0].findtext(f"{ATOM}id") == "https://example.com/blog/post-3/"
    assert atom.findtext(f"{ATOM}updated") == "2026-01-03T00:00:00Z"
    assert {c.get("term") for c in entries[0].findall(f"{ATOM}category")} == {"Python", "طراحی"}

    head = read(root, "output/index.html")
    assert '<link rel="alternate" type="application/rss+xml" href="/feed.xml"' in head
    assert '<link rel="alternate" type="application/atom+xml" href="/atom.xml"' in head


def test_feeds_are_reproducible_and_respect_base_path(tmp_path, monkeypatch):
    overrides = {"site": {"base_url": "https://user.github.io/repo", "language": "fa"}}
    files = {"source/blog/salam.md": page("سلام دنیا", date="2026-03-01")}
    root = _build(tmp_path, monkeypatch, overrides, files)
    first = read(root, "output/feed.xml")
    build_site(root)
    assert read(root, "output/feed.xml") == first
    rss = ET.fromstring(first)
    links = [i.findtext("link") for i in rss.findall("channel/item")]
    assert "https://user.github.io/repo/blog/%D8%B3%D9%84%D8%A7%D9%85-%D8%AF%D9%86%DB%8C%D8%A7/" in links
    assert rss.findtext("channel/language") == "fa"
    assert 'href="/repo/feed.xml"' in read(root, "output/index.html")


def test_feed_settings(tmp_path, monkeypatch):
    overrides = {"feeds": {"atom": "", "limit": 2, "full_content": True}}
    root = _build(tmp_path, monkeypatch, overrides, _posts(3))
    assert not (root / "output/atom.xml").exists()
    rss = ET.fromstring(read(root, "output/feed.xml"))
    items = rss.findall("channel/item")
    assert len(items) == 2
    assert "<p>Body 3.</p>" in items[0].findtext("description")


@pytest.mark.parametrize("plugins", [base_config()["extensions"]["enabled"]])
def test_no_feeds_without_the_plugin(tmp_path, monkeypatch, plugins):
    root = make_site(tmp_path / "site", {"extensions": {"enabled": plugins}}, _posts(1))
    monkeypatch.chdir(root)
    build_site(root)
    assert not (root / "output/feed.xml").exists()
    assert "application/rss+xml" not in read(root, "output/index.html")


def test_same_day_posts_sort_by_time(tmp_path, monkeypatch):
    files = {
        "source/blog/late.md": page("AAA Late", date="2026-02-02 18:30:15"),
        "source/blog/early.md": page("ZZZ Early", date="2026-02-02 08:00:00"),
        "source/blog/iso.md": page("MMM Mid", date="2026-02-02T12:00:00"),
    }
    root = _build(tmp_path, monkeypatch, files=files)
    html = read(root, "output/blog/index.html")
    assert html.index("AAA Late") < html.index("MMM Mid") < html.index("ZZZ Early")
    # Title/path is only a fallback when the datetime is exactly the same.
    ties = {
        "source/blog/charlie.md": page("Charlie", date="2026-02-03 10:00:00"),
        "source/blog/alpha.md": page("Alpha", date="2026-02-03 10:00:00"),
    }
    tied = _build(tmp_path / "ties", monkeypatch, files=ties)
    listing = read(tied, "output/blog/index.html")
    assert listing.index("Alpha") < listing.index("Charlie")


def test_feed_pubdate_uses_the_full_datetime(tmp_path, monkeypatch):
    files = {"source/blog/timed.md": page("Timed", date="2026-03-22 16:45:30", summary="At tea time")}
    root = _build(tmp_path, monkeypatch, files=files)
    rss = ET.fromstring(read(root, "output/feed.xml"))
    item = next(i for i in rss.findall("channel/item") if i.findtext("title") == "Timed")
    assert item.findtext("pubDate") == "Sun, 22 Mar 2026 16:45:30 +0000"
    assert rss.findtext("channel/lastBuildDate") == "Sun, 22 Mar 2026 16:45:30 +0000"
    atom = ET.fromstring(read(root, "output/atom.xml"))
    entry = next(e for e in atom.findall("{http://www.w3.org/2005/Atom}entry") if e.findtext("{http://www.w3.org/2005/Atom}title") == "Timed")
    assert entry.findtext("{http://www.w3.org/2005/Atom}published") == "2026-03-22T16:45:30Z"
    # Timezone offsets are stored as UTC so the feed is the same on every machine.
    files = {"source/blog/tehran.md": page("Tehran", date="2026-03-22T16:45:30+03:30")}
    offset = _build(tmp_path / "tz", monkeypatch, files=files)
    tehran = ET.fromstring(read(offset, "output/feed.xml"))
    item = next(i for i in tehran.findall("channel/item") if i.findtext("title") == "Tehran")
    assert item.findtext("pubDate") == "Sun, 22 Mar 2026 13:15:30 +0000"
