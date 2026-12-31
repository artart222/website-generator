"""Phase 5: the build-time search index and the search island."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.site_factory import build_site, make_site, page, read, run_node

SEARCH_JS = (
    Path(__file__).resolve().parent.parent
    / "packages"
    / "wg-core"
    / "core"
    / "static"
    / "search"
    / "search.js"
)

FILES = {
    "source/blog/tea.md": page(
        "Persian tea",
        "Brewing <em>كتاب</em> tea in ۱۴۰۳ with a samovar.",
        date="2026-01-03",
        tags=["drinks"],
    ),
    "source/pages/secret.md": page("Secret", "Hidden page.", search=False),
    "source/pages/private.md": page("Private", "Not indexed.", noindex=True),
}


def _index(root: Path) -> dict:
    return json.loads(read(root, "output/search-index.json"))


def test_the_build_writes_an_index_of_searchable_pages(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", files=FILES)
    monkeypatch.chdir(root)
    build_site(root)
    index = _index(root)
    assert index["version"] == 1 and index["language"] == "en"
    titles = {entry["t"] for entry in index["pages"]}
    assert {"Home", "About", "First Post", "Persian tea"} <= titles
    assert not titles & {
        "Secret",
        "Private",
        "Blog",
    }  # opted out, noindex, collection index
    tea = next(entry for entry in index["pages"] if entry["t"] == "Persian tea")
    assert tea["u"] == "/blog/persian-tea/"
    assert "<em>" not in tea["x"] and "samovar" in tea["x"]
    assert tea["c"] == "blog" and tea["k"] == ["drinks"]
    assert (root / "output/assets/wg/search/search.js").is_file()
    assert (root / "output/assets/wg/search/search.css").is_file()

    html = read(root, "output/about/index.html")
    assert 'data-wg-search data-index="/search-index.json"' in html
    assert (
        '<label class="wg-search__label" for="wg-search-input">Search this site</label>'
        in html
    )
    assert '<script src="/assets/wg/search/search.js" defer></script>' in html
    assert 'href="/assets/wg/search/search.css"' in html


def test_text_is_cut_to_text_chars(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site",
        {"search": {"text_chars": 10}},
        files={"source/pages/long.md": page("Long", "word " * 200)},
    )
    monkeypatch.chdir(root)
    build_site(root)
    long_entry = next(entry for entry in _index(root)["pages"] if entry["t"] == "Long")
    assert len(long_entry["x"]) == 10


def test_search_can_be_turned_off(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", {"search": {"enabled": False}})
    monkeypatch.chdir(root)
    build_site(root)
    assert not (root / "output/search-index.json").exists()
    assert not (root / "output/assets/wg/search").exists()
    html = read(root, "output/about/index.html")
    assert "wg-search" not in html and "search.js" not in html


def test_index_and_island_work_under_base_path(tmp_path, monkeypatch):
    root = make_site(
        tmp_path / "site", {"site": {"base_url": "https://you.github.io/repo/"}}
    )
    monkeypatch.chdir(root)
    build_site(root)
    urls = {entry["u"] for entry in _index(root)["pages"]}
    assert "/repo/about/" in urls and all(url.startswith("/repo/") for url in urls)
    html = read(root, "output/about/index.html")
    assert 'data-index="/repo/search-index.json"' in html
    assert 'src="/repo/assets/wg/search/search.js"' in html


@pytest.mark.parametrize(
    "theme",
    ["minimal-blog", "docs-basic", "editorial-ledger", "midnight-zine", "sunlit-notes"],
)
def test_every_theme_shows_the_island_in_persian(tmp_path, monkeypatch, theme):
    root = make_site(
        tmp_path / "site", {"site": {"language": "fa"}, "theme": {"name": theme}}
    )
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/about/index.html")
    assert html.count("data-wg-search") == 1
    assert "جست‌وجو در سایت" in html
    assert "نتیجه‌ای برای «{query}» پیدا نشد." in html
    assert _index(root)["language"] == "fa"


def test_built_pages_with_search_pass_the_accessibility_checks(tmp_path, monkeypatch):
    from scripts.check_accessibility import check_html, html_files

    root = make_site(tmp_path / "site", {"site": {"language": "fa"}})
    monkeypatch.chdir(root)
    build_site(root)
    problems = []
    for path in html_files([root / "output"]):
        problems += check_html(path.read_text(encoding="utf-8"), str(path))
    assert problems == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("كتاب", "کتاب"),  # Arabic kaf/yeh -> Persian
        ("علي", "علی"),
        ("مدرسة", "مدرسه"),
        ("كِتَابٌ", "کتاب"),  # diacritics dropped
        ("می\u200cخواهم", "می خواهم"),  # ZWNJ is a word break
        ("۱۴۰۳ و ٢٠٢٦", "1403 و 2026"),
        ("آب أو إذا", "اب او اذا"),
        ("  Hello   WORLD ", "hello world"),
        ("ﻛﺘﺎﺏ", "کتاب"),  # presentation forms via NFKC
        ("کـــتاب", "کتاب"),  # tatweel
        ("co\u00adoperate", "cooperate"),  # soft hyphen joins one word
        ("Static\u00adSite generator", "staticsite generator"),
        ("می\u00adشود", "میشود"),  # soft hyphen is not a word break
        ("کتاب\u00adها", "کتابها"),
        ("می\u00ad\u200cشود", "می شود"),  # ZWNJ next to it still breaks
    ],
)
def test_normalize(text, expected):
    from core.search import normalize

    assert normalize(text) == expected


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_browser_normalizes_like_the_build():
    from core.search import compact, normalize

    samples = [
        "كتاب",
        "علي",
        "مدرسة",
        "كِتَابٌ",
        "می\u200cخواهم",
        "۱۴۰۳ و ٢٠٢٦",
        "آب أو إذا",
        "ﻛﺘﺎﺏ",
        "Ünïcode ÇA",
        "کـــتاب",
        "کتاب\u200cهای تازه",
        "به\u200cموقع و شبه علم",
        "co\u00adoperate",
        "Static\u00adSite generator",
        "می\u00adشود",
        "کتاب\u00adها",
        "می\u00ad\u200cشود",
        "به\u00ad موقع",
    ]
    script = (
        f"const s = require({json.dumps(str(SEARCH_JS))});"
        f"const samples = {json.dumps(samples)};"
        "const entries = s.prepare(["
        "{t: 'Persian tea', x: 'Brewing كتاب tea in ۱۴۰۳'},"
        "{t: 'Tea set', x: 'copper'},"
        "{t: 'Coffee', x: 'no match'}]);"
        "const hits = s.search(entries, 'TEA کتاب 1403').map(h => h.entry.page.t);"
        "const order = s.search(entries, 'tea').map(h => h.entry.page.t);"
        "console.log(JSON.stringify({n: samples.map(s.normalize), c: samples.map(s.compact), hits, order}));"
    )
    result = run_node("node", script, check=True)
    data = json.loads(result.stdout)
    assert data["n"] == [normalize(sample) for sample in samples]
    assert data["c"] == [compact(sample) for sample in samples]
    assert data["hits"] == ["Persian tea"]
    assert data["order"] == [
        "Tea set",
        "Persian tea",
    ]  # title starting with the word first


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_search_matches_persian_zwnj_space_and_joined_forms():
    script = (
        f"const s = require({json.dumps(str(SEARCH_JS))});"
        "const entries = s.prepare(["
        "{t: 'Post A', x: 'این کار هر روز به\\u200cموقع انجام می\\u200cشود.'},"
        "{t: 'Post B', x: 'برنامه جدید فردا بموقع منتشر میشود.'},"
        "{t: 'Post C', x: 'درخواست شما به موقع بررسی می شود.'},"
        "{t: 'Post D', x: 'کتاب\\u200cهای تازه در قفسه کتاب\\u200cها چیده شده\\u200cاند.'},"
        "{t: 'Post E', x: 'امروز چند کتابها را خریدم.'},"
        "{t: 'Post F', x: 'کتاب ها در کتابخانه محله امانت داده می شوند.'},"
        "{t: 'Post G', x: 'hello world 123'},"
        "]);"
        "const find = q => s.search(entries, q).map(h => h.entry.page.t);"
        "console.log(JSON.stringify({"
        "zwnj: find('می\\u200cشود'),"
        "space: find('می شود'),"
        "joined: find('میشود'),"
        "beh_zwnj: find('به\\u200cموقع'),"
        "beh_space: find('به موقع'),"
        "beh_joined: find('بموقع'),"
        "plurals_zwnj: find('کتاب\\u200cها'),"
        "plurals_space: find('کتاب ها'),"
        "plurals_joined: find('کتابها'),"
        "arabic_joined: find('كتابها'),"
        "ascii_not_joined: find('helloworld'),"
        "}));"
    )
    result = run_node("node", script, check=True)
    data = json.loads(result.stdout)
    assert data["zwnj"] == ["Post A", "Post B", "Post C"]
    assert data["space"] == ["Post A", "Post B", "Post C"]
    assert data["joined"] == ["Post A", "Post B", "Post C"]
    assert data["beh_zwnj"] == ["Post A", "Post B", "Post C"]
    assert data["beh_space"] == ["Post A", "Post B", "Post C"]
    assert data["beh_joined"] == ["Post A", "Post B", "Post C"]
    assert data["plurals_zwnj"] == ["Post D", "Post E", "Post F"]
    assert data["plurals_space"] == ["Post D", "Post E", "Post F"]
    assert data["plurals_joined"] == ["Post D", "Post E", "Post F"]
    assert data["arabic_joined"] == ["Post D", "Post E", "Post F"]
    assert data["ascii_not_joined"] == []


def test_soft_hyphens_join_one_word_and_keep_persian_word_starts():
    from core.search import compact_with_starts, has_compact_word_match, normalize

    # A soft hyphen is an optional break hint inside one word, so it is removed
    # instead of becoming a space like ZWNJ.
    assert normalize("co\u00adoperate") == "cooperate"
    assert normalize("می\u00adشود") == "میشود"
    assert normalize("می\u200cشود") == "می شود"

    text, starts = compact_with_starts("انجام می\u00adشود")
    assert text == "انجاممیشود"
    assert starts == [0, 5]
    assert has_compact_word_match(text, starts, "میشود")
    assert not has_compact_word_match(text, starts, "اممی")

    # Removing the soft hyphen must not move the recorded start of the next word.
    text, starts = compact_with_starts("این\u00ad امروز نام دارد")
    assert starts == [0, 3, 8, 11]
    assert has_compact_word_match(text, starts, "نام")
    assert not has_compact_word_match(text, starts, "ینام")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_search_matches_soft_hyphenated_content_and_queries():
    script = (
        f"const s = require({json.dumps(str(SEARCH_JS))});"
        "const entries = s.prepare(["
        "{t: 'Co\\u00adoperate', x: 'Teams co\\u00adoperate on a static\\u00adsite build.'},"
        "{t: 'Plain words', x: 'Nothing hyphenated here.'},"
        "{t: 'Soft hyphen', x: 'این کار هر روز انجام می\\u00adشود.'},"
        "{t: 'Joined', x: 'برنامه فردا میشود.'},"
        "{t: 'ZWNJ', x: 'کار امروز می\\u200cشود.'},"
        "]);"
        "const find = q => s.search(entries, q).map(h => h.entry.page.t);"
        "console.log(JSON.stringify({"
        "cooperate: find('cooperate'),"
        "cooperate_shy: find('co\\u00adoperate'),"
        "staticsite: find('staticsite'),"
        "static_site: find('static site'),"
        "mishavad: find('میشود'),"
        "mishavad_shy: find('می\\u00adشود'),"
        "mishavad_zwnj: find('می\\u200cشود'),"
        "}));"
    )
    result = run_node("node", script, check=True)
    data = json.loads(result.stdout)
    # Indexed content with a soft hyphen is found by the plain query and vice versa.
    assert data["cooperate"] == ["Co\u00adoperate"]
    assert data["cooperate_shy"] == ["Co\u00adoperate"]
    assert data["staticsite"] == ["Co\u00adoperate"]
    # Plain substring matching still finds "static" and "site" inside "staticsite".
    assert data["static_site"] == ["Co\u00adoperate"]
    # Persian soft-hyphen, joined and ZWNJ forms all find each other.
    expected = {"Soft hyphen", "Joined", "ZWNJ"}
    assert set(data["mishavad"]) == expected
    assert set(data["mishavad_shy"]) == expected
    assert set(data["mishavad_zwnj"]) == expected


def test_compact_keeps_word_end_beh_and_tracks_word_starts():
    from core.search import compact, compact_with_starts, has_compact_word_match

    # Standalone به contracts to ب, but word-final به in تجربه/کعبه must not.
    assert compact("تجربه") == "تجربه"
    assert compact("کعبه") == "کعبه"
    assert compact("تجربه کار") == "تجربهکار"
    assert compact("به موقع") == "بموقع"
    assert compact("به\u200cموقع") == "بموقع"

    text, starts = compact_with_starts("این امروز")
    assert text == "اینامروز"
    assert starts == [0, 3]
    assert not has_compact_word_match(text, starts, "نام")
    assert not has_compact_word_match(text, starts, "ینام")

    text, starts = compact_with_starts("این امروز نام دارد")
    assert has_compact_word_match(text, starts, "نام")

    text, starts = compact_with_starts("کتاب\u200cخانه شهر")
    assert has_compact_word_match(text, starts, "کتابخانه")
    assert not has_compact_word_match(text, starts, "تابخ")

    text, starts = compact_with_starts("انجام می\u200cشود")
    assert has_compact_word_match(text, starts, "میشود")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_search_rejects_cross_word_boundary_compact_false_positives():
    script = (
        f"const s = require({json.dumps(str(SEARCH_JS))});"
        "const entries = s.prepare(["
        "{t: 'این امروز', x: 'متن کوتاه درباره روز'},"
        "{t: 'تجربه تازه', x: 'تجربه کار در کعبه و سفر'},"
        "{t: 'کتاب\\u200cخانه', x: 'من به\\u200cسوی خانه می\\u200cروم.'},"
        "{t: 'میروم', x: 'کتابخانه نزدیک به موقع باز می شود.'},"
        "{t: 'نام کاربری', x: 'راهنمای انتخاب نام'},"
        "{t: 'خوب کار', x: 'شروع کار تازه'},"
        "]);"
        "const find = q => s.search(entries, q).map(h => h.entry.page.t);"
        "console.log(JSON.stringify({"
        "cross_nam: find('نام'),"
        "cross_inam: find('ینام'),"
        "cross_tabkh: find('تابخ'),"
        "cross_omb: find('ومب'),"
        "cross_beh_word: find('ببسیار'),"
        "tajrobeh_joined: find('بکار'),"
        "beh_kar_in_khub: find('به کار'),"
        "tajrobeh: find('تجربه'),"
        "kabeh: find('کعبه'),"
        "ketabkhaneh: find('کتابخانه'),"
        "ketab_khaneh_zwnj: find('کتاب\\u200cخانه'),"
        "miravam: find('میروم'),"
        "mi_ravam_zwnj: find('می\\u200cروم'),"
        "besuy: find('بسوی'),"
        "}));"
    )
    result = run_node("node", script, check=True)
    data = json.loads(result.stdout)
    # نام must match only real occurrences (normal match), never این امروز.
    assert data["cross_nam"] == ["نام کاربری"]
    assert data["cross_inam"] == []
    # کتاب‌خانه must not match تابخ across the ZWNJ break; only the
    # joined word کتابخانه inside the میروم entry matches normally.
    assert data["cross_tabkh"] == ["میروم"]
    assert data["cross_omb"] == []
    assert data["cross_beh_word"] == []
    # Standalone به must not contract inside تجربه/کعبه, and contracted بکار
    # must not match across خوب کار at a non-word-start offset.
    assert data["tajrobeh_joined"] == []
    # خوب کار must not match به کار via contracted بکار inside خوبکار;
    # only تجربه تازه matches because its text contains به and کار as substrings.
    assert data["beh_kar_in_khub"] == ["تجربه تازه"]
    assert data["tajrobeh"] == ["تجربه تازه"]
    assert data["kabeh"] == ["تجربه تازه"]
    # Intended ZWNJ-aware and joined-word matches remain intact.
    assert set(data["ketabkhaneh"]) == {"کتاب\u200cخانه", "میروم"}
    assert set(data["ketab_khaneh_zwnj"]) == {"کتاب\u200cخانه", "میروم"}
    assert set(data["miravam"]) == {"کتاب\u200cخانه", "میروم"}
    assert set(data["mi_ravam_zwnj"]) == {"کتاب\u200cخانه", "میروم"}
    assert data["besuy"] == ["کتاب\u200cخانه"]


def test_index_includes_optional_tags_categories_jalali_date_and_rial_price(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from core.search import build_index

    def make_page(**kwargs):
        defaults = {
            "title": "Item",
            "summary": "",
            "description": "",
            "processed_content": "<p>Body</p>",
            "collection": "blog",
            "tags": [],
            "categories": [],
            "date": "",
            "draft": False,
            "is_collection_index": False,
            "page_type": "page",
            "layout": "",
            "model_name": None,
            "model_data": {},
            "metadata": {},
            "get_root_rel_url": lambda: "/item/",
            "is_not_found_page": lambda: False,
            "get_output_path": lambda: tmp_path / "item" / "index.html",
        }
        defaults.update(kwargs)
        return SimpleNamespace(**defaults)

    post = make_page(
        title="Autumn Tea",
        collection="blog",
        tags=["drinks", "tea"],
        categories=["guides", "guides"],
        date="2026-01-03",
        get_root_rel_url=lambda: "/blog/autumn-tea/",
    )
    product_rial = make_page(
        title="Samovar",
        collection="shop",
        layout="product",
        model_name="product",
        categories=["kitchen"],
        model_data={"price": "3,290,000", "currency": "IRR", "sku": "SMV-1"},
        get_root_rel_url=lambda: "/shop/samovar/",
    )
    product_toman = make_page(
        title="Teapot",
        collection="shop",
        page_type="product",
        model_data={"price": 250000, "currency": "IRT"},
        get_root_rel_url=lambda: "/shop/teapot/",
    )
    product_usd = make_page(
        title="Export Mug",
        collection="shop",
        page_type="product",
        model_data={"price": 15, "currency": "USD"},
        get_root_rel_url=lambda: "/shop/export-mug/",
    )
    plain = make_page(title="Plain", collection="", get_root_rel_url=lambda: "/plain/")

    index = build_index(
        [post, product_rial, product_toman, product_usd, plain],
        {"site": {"language": "fa"}},
        "",
    )
    by_title = {item["t"]: item for item in index["pages"]}
    assert by_title["Autumn Tea"]["k"] == ["drinks", "tea"]
    assert by_title["Autumn Tea"]["cat"] == ["guides"]
    assert by_title["Autumn Tea"]["jd"] == "1404-10-13"
    assert "p" not in by_title["Autumn Tea"]

    assert by_title["Samovar"]["cat"] == ["kitchen"]
    assert by_title["Samovar"]["p"] == 3290000
    assert by_title["Teapot"]["p"] == 2500000
    assert "p" not in by_title["Export Mug"]

    for optional in ("k", "cat", "jd", "p", "c"):
        assert optional not in by_title["Plain"]


def test_search_box_renders_accessible_filter_controls(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site", {"site": {"language": "fa"}})
    monkeypatch.chdir(root)
    build_site(root)
    html = read(root, "output/about/index.html")
    assert "data-wg-filters" in html
    assert 'data-wg-filter="tag"' in html
    assert 'data-wg-filter="category"' in html
    assert 'data-wg-filter="date"' in html
    assert 'data-wg-filter="minPrice"' in html
    assert 'data-wg-filter="maxPrice"' in html
    assert "برچسب" in html and "دسته" in html and "سال (شمسی)" in html
    assert "حداقل قیمت (ریال)" in html and "حداکثر قیمت (ریال)" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_search_js_filters_by_facets_and_price():
    script = (
        f"const s = require({json.dumps(str(SEARCH_JS))});"
        "const pages = ["
        "{t: 'Post 1404', x: 'tea guide', k: ['tea'], cat: ['guides'], jd: '1404-10-13'},"
        "{t: 'Post 1405', x: 'tea news', k: ['tea', 'news'], cat: ['news'], jd: '1405-01-02'},"
        "{t: 'Cheap Cup', x: 'ceramic tea cup', k: ['tea'], cat: ['cups'], p: 500000},"
        "{t: 'Gold Samovar', x: 'brass samovar', k: ['tea'], cat: ['samovar'], p: 3290000},"
        "];"
        "const entries = s.prepare(pages);"
        "const titles = (q, f) => s.search(entries, q, f).map(h => h.entry.page.t);"
        "console.log(JSON.stringify({"
        "facets: s.facets(pages),"
        "by_tag: titles('', {tag: 'news'}),"
        "by_cat: titles('', {category: 'guides'}),"
        "by_year: titles('', {date: '1404'}),"
        "by_price: titles('', {minPrice: 400000, maxPrice: 1000000}),"
        "combined: titles('tea', {tag: 'tea', minPrice: 1000000}),"
        "empty_no_filter: titles('', {}),"
        "}));"
    )
    result = run_node("node", script, check=True)
    data = json.loads(result.stdout)
    assert data["facets"] == {
        "tags": ["news", "tea"],
        "categories": ["cups", "guides", "news", "samovar"],
        "dates": ["1405", "1404"],
        "hasPrices": True,
    }
    assert data["by_tag"] == ["Post 1405"]
    assert data["by_cat"] == ["Post 1404"]
    assert data["by_year"] == ["Post 1404"]
    assert data["by_price"] == ["Cheap Cup"]
    assert data["combined"] == ["Gold Samovar"]
    assert data["empty_no_filter"] == []


def test_search_index_is_deterministic_across_builds(tmp_path):
    files = {}
    for i, name in enumerate(["zeta", "alpha", "nested/middle"]):
        files[f"source/blog/{name}.md"] = page(
            f"Product {i}",
            "کتاب امروز منتشر می‌شود. Several fields on this page.",
            date="2026-01-03",
            tags=["zulu", "alpha", "کتاب", "zulu", "beta", "gamma"],
            categories=["kitchen", "books", "آلفا", "kitchen", "digital"],
            price=0 if i == 2 else 250000 + i,
            currency="IRT" if i == 1 else "IRR",
        )
    files["source/pages/undated.md"] = page(
        "Undated",
        "No date on this page.",
        tags="zeta, alpha, beta",
        category="guides",
    )
    root = make_site(
        tmp_path / "site",
        {"site": {"language": "fa"}},
        files=files,
    )
    repo = Path(__file__).resolve().parent.parent
    code = (
        "from pathlib import Path\n"
        "from tests.site_factory import build_site\n"
        "build_site(Path.cwd())\n"
    )
    outputs = []
    sources = sorted((root / "source").rglob("*.md"))
    for attempt, seed in enumerate(["1", "12345"]):
        ordered = list(reversed(sources)) if attempt else sources
        for i, source in enumerate(ordered):
            content = source.read_bytes()
            source.unlink()
            source.write_bytes(content)
            timestamp = 1700000000 + attempt * 10000 + i * 100
            os.utime(source, (timestamp, timestamp))
        shutil.rmtree(root / "output", ignore_errors=True)
        env = {
            **os.environ,
            "PYTHONHASHSEED": seed,
            "PYTHONPATH": os.pathsep.join(
                [str(repo), *[path for path in sys.path if path]]
            ),
        }
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        outputs.append((root / "output" / "search-index.json").read_bytes())

    assert outputs[0] == outputs[1]
    entries = {entry["t"]: entry for entry in json.loads(outputs[0])["pages"]}
    for i in range(3):
        entry = entries[f"Product {i}"]
        assert entry["k"] == ["zulu", "alpha", "کتاب", "beta", "gamma"]
        assert entry["cat"] == ["kitchen", "books", "آلفا", "digital"]
        assert entry["jd"] == "1404-10-13"
    assert entries["Product 0"]["p"] == 250000
    assert entries["Product 1"]["p"] == 2500010
    assert entries["Product 2"]["p"] == 0
    assert "jd" not in entries["Undated"]
    assert entries["Undated"]["cat"] == ["guides"]


def test_built_search_css_keeps_filter_custom_properties_and_focus_outlines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_site(tmp_path / "site", files=FILES)
    monkeypatch.chdir(root)
    build_site(root)

    css = read(root, "output/assets/wg/search/search.css")

    custom_properties = (
        "--wg-search-filter-gap",
        "--wg-search-filter-label-color",
        "--wg-search-filter-color",
        "--wg-search-filter-surface",
        "--wg-search-filter-border",
        "--wg-search-filter-radius",
        "--wg-search-filter-focus",
        "--wg-search-meta-color",
    )
    for prop in custom_properties:
        assert f"var({prop}" in css

    focus_rule = re.search(
        r"\.wg-search__select:focus-visible,\s*"
        r"\.wg-search__price:focus-visible\s*\{([^}]*)\}",
        css,
    )
    assert focus_rule is not None
    assert re.search(r"\boutline\s*:", focus_rule.group(1))

