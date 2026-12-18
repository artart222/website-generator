"""Issue #18: the opt-in ``llms.txt`` and ``llms-full.txt`` output."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from core.llms import strip_front_matter
from plugins.sitemap_generator import SITEMAP_NAMESPACE

from tests.site_factory import build_site, make_site, page, read

ENABLED = {"llms": {"enabled": True}}
FULL = {"llms": {"enabled": True, "full_output": True}}

FILES = {
    "source/blog/first-post.md": page(
        "First Post",
        "See [about](/about/).",
        date="2026-01-02",
        summary="The first\npost summary",
    ),
    "source/blog/second-post.md": page(
        "Second Post",
        "Second body.",
        date="2026-01-03",
        description="Second description",
    ),
    "source/blog/persian.md": page(
        "سلام دنیا",
        "این متن **فارسی** است.",
        date="2026-01-04",
        summary="خلاصه‌ی نوشته",
    ),
    "source/blog/draft.md": page("Draft Post", "Not published.", draft=True),
    "source/pages/secret.md": page("Secret", "Hidden page.", search=False),
    "source/pages/private.md": page("Private", "Not indexed.", noindex=True),
    "source/pages/404.md": page("Not Found", "Missing.", type="404"),
}


def _build(tmp_path: Path, monkeypatch, overrides=None, files=None) -> Path:
    root = make_site(tmp_path / "site", overrides, files)
    monkeypatch.chdir(root)
    build_site(root)
    return root


def _entries(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("- [")]


def _full_urls(text: str) -> list[str]:
    lines = text.splitlines()
    return [
        lines[i + 1]
        for i, line in enumerate(lines)
        if line.startswith("## ") and i + 1 < len(lines)
    ]


def test_option_off_writes_nothing(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, files=FILES)
    assert not (root / "output/llms.txt").exists()
    assert not (root / "output/llms-full.txt").exists()


def test_disabled_with_full_output_writes_nothing(tmp_path, monkeypatch):
    root = _build(
        tmp_path,
        monkeypatch,
        {"llms": {"enabled": False, "full_output": True}},
        files=FILES,
    )
    assert not (root / "output/llms.txt").exists()
    assert not (root / "output/llms-full.txt").exists()


def test_llms_txt_has_header_groups_and_entries(tmp_path, monkeypatch):
    overrides = {
        **ENABLED,
        "site": {"name": "Bazaar", "description": "Handmade\ntea trays."},
    }
    root = _build(tmp_path, monkeypatch, overrides, files=FILES)
    text = read(root, "output/llms.txt")
    assert text.startswith("# Bazaar\n\n> Handmade tea trays.\n")
    # Collections follow content.collections order: blog, then pages.
    assert text.index("\n## Blog\n") < text.index("\n## Pages\n")
    assert (
        "- [First Post](https://example.com/blog/first-post/): The first post summary"
        in text
    )
    assert (
        "- [Second Post](https://example.com/blog/second-post/): Second description"
        in text
    )
    # No summary or description: no ": ..." part.
    assert "- [About](https://example.com/about/)\n" in text
    assert not (root / "output/llms-full.txt").exists()


def test_empty_site_name_and_description_fall_back(tmp_path, monkeypatch):
    root = _build(
        tmp_path, monkeypatch, {**ENABLED, "site": {"name": "", "description": ""}}
    )
    text = read(root, "output/llms.txt")
    assert text.startswith("# Website Generator\n")
    assert "\n> " not in text


def test_output_is_deterministic_and_matches_sitemap_urls(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, FULL, files=FILES)
    first = read(root, "output/llms.txt")
    first_full = read(root, "output/llms-full.txt")
    build_site(root)
    assert read(root, "output/llms.txt") == first
    assert read(root, "output/llms-full.txt") == first_full
    sitemap = ET.fromstring(read(root, "output/sitemap.xml"))
    locs = {
        el.text
        for el in sitemap.findall(
            f"{{{SITEMAP_NAMESPACE}}}url/{{{SITEMAP_NAMESPACE}}}loc"
        )
    }
    for line in _entries(first):
        url = line.split("](", 1)[1].split(")", 1)[0]
        assert url in locs, url


def test_base_path_is_kept_in_absolute_urls(tmp_path, monkeypatch):
    root = _build(
        tmp_path,
        monkeypatch,
        {
            **ENABLED,
            "site": {"base_url": "https://user.github.io", "base_path": "/repo"},
        },
        files=FILES,
    )
    text = read(root, "output/llms.txt")
    assert "- [About](https://user.github.io/repo/about/)" in text
    assert "- [Home](https://user.github.io/repo/)" in text
    assert "(https://user.github.io/about/)" not in text


def test_base_url_path_is_used_as_base_path(tmp_path, monkeypatch):
    root = _build(
        tmp_path,
        monkeypatch,
        {**ENABLED, "site": {"base_url": "https://user.github.io/repo"}},
        files=FILES,
    )
    assert "- [About](https://user.github.io/repo/about/)" in read(
        root, "output/llms.txt"
    )


def test_excluded_pages_are_left_out_of_both_files(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, FULL, files=FILES)
    short = read(root, "output/llms.txt")
    full = read(root, "output/llms-full.txt")
    for text in (short, full):
        for missing in ("Draft Post", "Secret", "Private", "Not Found", "/404"):
            assert missing not in text, missing
    # The collection index page itself is not listed as an entry.
    assert "(https://example.com/blog/)" not in short


def test_persian_page_is_utf8_with_an_encoded_url(tmp_path, monkeypatch):
    root = _build(
        tmp_path, monkeypatch, {**FULL, "site": {"language": "fa"}}, files=FILES
    )
    raw = (root / "output/llms.txt").read_bytes()
    text = raw.decode("utf-8")
    encoded = (
        "https://example.com/blog/%D8%B3%D9%84%D8%A7%D9%85-%D8%AF%D9%86%DB%8C%D8%A7/"
    )
    assert f"- [سلام دنیا]({encoded}): خلاصه‌ی نوشته" in text
    assert "\\\\u" not in text
    full = read(root, "output/llms-full.txt")
    assert f"## سلام دنیا\n{encoded}\n\nاین متن **فارسی** است." in full


def test_full_output_lists_the_same_pages_in_the_same_order(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, FULL, files=FILES)
    short = read(root, "output/llms.txt")
    full = read(root, "output/llms-full.txt")
    assert full.startswith("# Test Site\n")
    short_urls = [line.split("](", 1)[1].split(")", 1)[0] for line in _entries(short)]
    assert _full_urls(full) == short_urls
    assert (
        "## First Post\nhttps://example.com/blog/first-post/\n\nSee [about](/about/)."
        in full
    )
    assert "\n---\n" in full


def test_full_output_has_no_front_matter(tmp_path, monkeypatch):
    root = _build(tmp_path, monkeypatch, FULL, files=FILES)
    full = read(root, "output/llms-full.txt")
    assert "title: First Post" not in full
    assert "date:" not in full
    assert "summary:" not in full
    assert "draft:" not in full


def test_full_output_off_writes_only_llms_txt(tmp_path, monkeypatch):
    root = _build(
        tmp_path,
        monkeypatch,
        {"llms": {"enabled": True, "full_output": False}},
        files=FILES,
    )
    assert (root / "output/llms.txt").is_file()
    assert not (root / "output/llms-full.txt").exists()


def test_strip_front_matter_matches_the_processor():
    assert strip_front_matter("---\ntitle: A\n---\n\nBody\n") == "\nBody"
    assert strip_front_matter("Body only\n") == "Body only\n"
    assert strip_front_matter("---\nunterminated\n") == "---\nunterminated\n"
