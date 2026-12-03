"""Phase 2.7: theme accessibility and a demo without developer text."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

from tests.site_factory import REPO_ROOT, build_site, make_site, page, read

THEMES = sorted(p.name for p in (REPO_ROOT / "themes").iterdir() if (p / "theme.yaml").exists())


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def _tags(html: str) -> list[tuple[str, dict[str, str | None]]]:
    parser = _Collector()
    parser.feed(html)
    return parser.tags


@pytest.mark.parametrize("theme", THEMES)
def test_theme_landmarks_skip_link_and_current_page(tmp_path, monkeypatch, theme):
    root = make_site(
        tmp_path / "site",
        {"theme": {"name": theme}},
        {"source/pages/about.md": page("About", "![A tray](/assets/tray.png)")},
    )
    monkeypatch.chdir(root)
    build_site(root)

    for html_file in sorted((root / "output").rglob("*.html")):
        html = html_file.read_text(encoding="utf-8")
        tags = _tags(html)
        rel = html_file.relative_to(root / "output").as_posix()
        assert re.search(r'<html lang="en" dir="ltr">', html), rel
        body_index = next(i for i, (tag, _) in enumerate(tags) if tag == "body")
        first_link = next(attrs for tag, attrs in tags[body_index:] if tag == "a")
        assert first_link.get("href") == "#main-content", rel
        assert first_link.get("class") == "skip-link", rel
        mains = [attrs for tag, attrs in tags if tag == "main"]
        assert len(mains) == 1 and mains[0].get("id") == "main-content", rel
        assert all(attrs.get("aria-label") for tag, attrs in tags if tag == "nav"), rel
        assert all("alt" in attrs for tag, attrs in tags if tag == "img"), rel

    about = read(root, "output/about/index.html")
    current = re.findall(r'<a [^>]*aria-current="page"[^>]*>', about)
    assert len(current) == 1
    assert 'href="/about/"' in current[0]


def test_section_links_are_marked_but_not_current(tmp_path, monkeypatch):
    root = make_site(tmp_path / "site")
    monkeypatch.chdir(root)
    project = build_site(root)
    from core.rendering import mark_current_navigation

    items = project.site.build_navigation()
    marked = mark_current_navigation(items, "/blog/first-post/", "")
    blog = next(item for item in marked if item["url"] == "/blog/")
    assert blog["is_section"] and not blog["is_current"]
    home = next(item for item in marked if item["url"] == "/")
    assert not home["is_section"] and not home["is_current"]
    assert mark_current_navigation(items, "/repo/about/", "/repo") is not items


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_focus_styles_and_reduced_motion(theme):
    css = (REPO_ROOT / "themes" / theme / "styles" / "base.css").read_text(encoding="utf-8")
    assert ":focus-visible" in css
    assert ".skip-link:focus" in css
    assert "prefers-reduced-motion" in css


def _luminance(hex_color: str) -> float:
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize(
    "tokens_file",
    [*(REPO_ROOT / "themes" / t / "theme.yaml" for t in THEMES), REPO_ROOT / "theme.settings.yaml"],
    ids=lambda p: Path(p).parent.name if Path(p).name == "theme.yaml" else Path(p).name,
)
def test_theme_colors_meet_wcag_aa(tokens_file):
    colors = yaml.safe_load(Path(tokens_file).read_text(encoding="utf-8"))["tokens"]["colors"]
    for foreground in ("text", "muted", "accent"):
        for background in ("bg", "surface"):
            ratio = contrast(colors[foreground], colors[background])
            assert ratio >= 4.5, f"{foreground} on {background}: {ratio:.2f}"
    assert contrast(colors["accent-contrast"], colors["accent"]) >= 4.5


DEVELOPER_WORDS = re.compile(
    r"\b(demo|runtime|mock|static-first|islands?|adapter|placeholder|redirect_url|generator)\b",
    re.IGNORECASE,
)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


SHOPPER_KEYS = ("title", "summary", "description", "text", "html", "question", "answer", "label", "eyebrow", "note", "shipping_note", "lead_time", "badge")


def _shopper_text(front_matter: dict) -> list[str]:
    found: list[str] = []

    def walk(value, key=""):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, str(k))
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, str) and key in SHOPPER_KEYS:
            found.append(value)

    walk(front_matter)
    return found


@pytest.mark.parametrize(
    "path",
    sorted(
        p
        for p in (REPO_ROOT / "source").rglob("*.md")
        if "blogs" not in p.parts  # the journal post is an article about the project
    ),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_demo_store_pages_have_no_developer_text(path):
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---", 2)
    for value in [*_shopper_text(yaml.safe_load(front)), body]:
        assert not DEVELOPER_WORDS.search(value), value


def test_shopper_facing_strings_have_no_developer_text():
    config = yaml.safe_load((REPO_ROOT / "config.yaml").read_text(encoding="utf-8"))
    assert not DEVELOPER_WORDS.search(config["site"]["description"])
    for collection in config["content"]["collections"].values():
        assert not DEVELOPER_WORDS.search(str(collection.get("index", {}).get("description", "")))
    catalogs = [REPO_ROOT / "packages/wg-core/core/locales/en.json"]
    catalogs += [REPO_ROOT / "themes" / t / "locales" / "en.json" for t in THEMES]
    for catalog in catalogs:
        for key, value in json.loads(catalog.read_text(encoding="utf-8")).items():
            if key.startswith("_"):
                continue
            assert not DEVELOPER_WORDS.search(value), (catalog.name, key, value)
