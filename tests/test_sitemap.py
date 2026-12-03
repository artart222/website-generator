"""Phase 1.6: deterministic, valid sitemap.xml."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date

from plugins.sitemap_generator import SITEMAP_NAMESPACE, encode_url

from tests.site_factory import build_site, make_site, page, read

NS = {"s": SITEMAP_NAMESPACE}


def _build(tmp_path, monkeypatch, overrides=None, files=None):
    root = make_site(tmp_path / "site", overrides, files)
    monkeypatch.chdir(root)
    build_site(root)
    return root, read(root, "output/sitemap.xml")


def _locs(xml):
    return [el.text for el in ET.fromstring(xml).findall("s:url/s:loc", NS)]


def test_sitemap_is_valid_xml_with_the_sitemap_namespace(tmp_path, monkeypatch):
    _, xml = _build(tmp_path, monkeypatch)
    root = ET.fromstring(xml)
    assert root.tag == f"{{{SITEMAP_NAMESPACE}}}urlset"
    assert xml.startswith("<?xml version='1.0' encoding='UTF-8'?>\n")
    assert xml.endswith("</urlset>\n")


def test_sitemap_is_sorted_and_without_duplicates(tmp_path, monkeypatch):
    files = {f"source/blog/post-{n}.md": page(f"Post {n}", date=f"2026-0{n}-01") for n in (3, 1, 2)}
    _, xml = _build(tmp_path, monkeypatch, files=files)
    locs = _locs(xml)
    assert locs == sorted(locs)
    assert len(locs) == len(set(locs))


def test_sitemap_does_not_depend_on_the_build_day(tmp_path, monkeypatch):
    root, first = _build(tmp_path, monkeypatch)
    assert date.today().isoformat() not in first
    build_site(root)
    assert read(root, "output/sitemap.xml") == first
    entries = ET.fromstring(first).findall("s:url", NS)
    dated = {
        el.find("s:loc", NS).text: el.find("s:lastmod", NS).text
        for el in entries
        if el.find("s:lastmod", NS) is not None
    }
    assert dated == {"https://example.com/blog/first-post/": "2026-01-02"}


def test_sitemap_excludes_drafts_404_and_opted_out_pages(tmp_path, monkeypatch):
    files = {
        "source/pages/hidden.md": page("Hidden", sitemap=False),
        "source/pages/private.md": page("Private", noindex=True),
        "source/blog/draft.md": page("Draft", draft=True),
    }
    _, xml = _build(tmp_path, monkeypatch, files=files)
    locs = _locs(xml)
    assert not any(part in loc for loc in locs for part in ("hidden", "private", "draft", "404"))
    assert "https://example.com/about/" in locs


def test_sitemap_percent_encodes_persian_urls(tmp_path, monkeypatch):
    files = {"source/blog/salam.md": page("سلام دنیا", date="2026-12-03")}
    _, xml = _build(tmp_path, monkeypatch, {"site": {"language": "fa"}}, files)
    expected = "https://example.com/blog/%D8%B3%D9%84%D8%A7%D9%85-%D8%AF%D9%86%DB%8C%D8%A7/"
    assert expected in _locs(xml)
    assert "سلام" not in xml


def test_sitemap_escapes_xml_and_uses_base_path(tmp_path, monkeypatch):
    _, xml = _build(tmp_path, monkeypatch, {"site": {"base_url": "https://user.github.io/repo"}})
    assert "https://user.github.io/repo/" in _locs(xml)
    assert encode_url("https://example.com/a b/?q=1&x=2") == "https://example.com/a%20b/?q=1&x=2"


def test_sitemap_xml_escapes_urls():
    from core.config import Config
    from plugins.sitemap_generator import build_sitemap

    class StubPage:
        def __init__(self):
            self.draft = False
            self.date = None
            self.metadata = {}
            self.model_data = {}

        def get_root_rel_url(self):
            return "/search/"

        def get_abs_url(self):
            return "https://example.com/search/?q=tea&lang=fa"

    class StubSite:
        def get_pages(self):
            return [StubPage()]

    xml = build_sitemap(StubSite(), Config())
    assert "<loc>https://example.com/search/?q=tea&amp;lang=fa</loc>" in xml
    ET.fromstring(xml)


def test_sitemap_lastmod_includes_time_and_stays_date_only_otherwise(tmp_path, monkeypatch):
    files = {
        "source/blog/morning.md": page("Morning", date="2026-12-03 09:15:00"),
        "source/blog/afternoon.md": page("Afternoon", date="2026-12-03T16:45:30+03:30"),
        "source/blog/all-day.md": page("All Day", date="2026-12-04"),
    }
    _, xml = _build(tmp_path, monkeypatch, files=files)
    lastmods = {
        el.find("s:loc", NS).text: el.find("s:lastmod", NS).text
        for el in ET.fromstring(xml).findall("s:url", NS)
        if el.find("s:lastmod", NS) is not None
    }
    assert lastmods["https://example.com/blog/morning/"] == "2026-12-03T09:15:00Z"
    assert lastmods["https://example.com/blog/afternoon/"] == "2026-12-03T13:15:30Z"
    assert lastmods["https://example.com/blog/all-day/"] == "2026-12-04"
    assert lastmods["https://example.com/blog/first-post/"] == "2026-01-02"
