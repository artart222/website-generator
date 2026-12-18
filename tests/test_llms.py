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


PRODUCT = """---
title: Copper Tray
summary: A hammered tray.
description: A hand-hammered copper tray for tea.
sku: TRAY-01
price: 3290000
price_compare_at: 3560000
currency: IRR
availability: in_stock
highlights:
  - Hammered finish.
variants:
  - label: 34 cm tray
    price: 3290000
    note: Fits four glasses.
variant_name: Diameter
attributes:
  Finish: hammered copper
layout: product
blocks:
  - type: rich_text
    content:
      title: Hammered by hand
      html: <p>Shaped in <strong>Isfahan</strong>.</p>
  - type: faq
    content:
      title: Care
    items:
      - question: Does it darken?
        answer: Yes, slowly.
---

Wash by hand.
"""

PERSIAN_LANDING = """---
title: صفحهٔ فرود
blocks:
  - type: hero
    content:
      title: خوش آمدید
      text: متن <em>فارسی</em> بلوک
      actions:
        - label: فروشگاه
          url: /shop/
---

بدنهٔ صفحه.
"""


def _section(full: str, title: str) -> str:
    for chunk in full.split("\n---\n"):
        if chunk.lstrip().startswith(f"## {title}\n"):
            return chunk
    raise AssertionError(f"no section for {title!r}")


def test_block_based_pages_include_their_blocks_and_product_details(
    tmp_path, monkeypatch
):
    files = {
        "source/shop/tray.md": PRODUCT,
        "source/pages/landing.md": PERSIAN_LANDING,
    }
    root = _build(
        tmp_path,
        monkeypatch,
        {
            **FULL,
            "content": {
                "collections": {
                    "shop": {
                        "path": "./source/shop",
                        "type": "product",
                        "model": "product",
                        "route": {"prefix": "shop"},
                        "layout": "product",
                    }
                }
            },
        },
        files=files,
    )
    full = read(root, "output/llms-full.txt")

    tray = _section(full, "Copper Tray")
    for expected in (
        "- Price: IRR 3,290,000 (was IRR 3,560,000)",
        "- Description: A hand-hammered copper tray for tea.",
        "  - 34 cm tray (IRR 3,290,000): Fits four glasses.",
        "  - Hammered finish.",
        "  - Finish: hammered copper",
        "Wash by hand.",
        "### Hammered by hand",
        "Shaped in Isfahan.",
        "**Does it darken?**",
        "Yes, slowly.",
    ):
        assert expected in tray, expected
    assert tray.index("Wash by hand.") < tray.index("### Hammered by hand")

    landing = _section(full, "صفحهٔ فرود")
    assert "### خوش آمدید" in landing
    assert "متن فارسی بلوک" in landing
    assert "[فروشگاه](/shop/)" in landing
    assert "بدنهٔ صفحه." in landing
    assert landing.index("### خوش آمدید") < landing.index("بدنهٔ صفحه.")

    for chunk in (tray, landing):
        assert "<" not in chunk and ">" not in chunk.replace("->", "")
        for yaml_key in ("blocks:", "sku:", "price:", "content:", "type:"):
            assert yaml_key not in chunk, yaml_key

    # A regular Markdown page still emits its Markdown body unchanged.
    post = _section(full, "First Post")
    assert post.rstrip().endswith("See [about](/about/).")
    assert "###" not in post
