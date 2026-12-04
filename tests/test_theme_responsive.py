"""Checks that every bundled theme can reflow on a narrow screen (WCAG 1.4.10).

No browser is needed. The static tests read each theme's ``base.html`` and CSS;
the built-page tests build the blog starter in English and Persian and look at
the header's menu markup. ``scripts/check_accessibility.py`` also requires a
viewport meta tag and a labelled menu toggle on built HTML.
"""

from __future__ import annotations

import re

import pytest
import yaml
from bs4 import BeautifulSoup

from tests.site_factory import THEMES_ROOT

THEMES = sorted(p.name for p in THEMES_ROOT.iterdir() if (p / "theme.yaml").exists())
STICKY = {"minimal-blog", "docs-basic", "midnight-zine"}

VIEWPORT = re.compile(r'<meta\s+[^>]*name=["\']viewport["\'][^>]*>', re.IGNORECASE)
DEVICE_WIDTH = re.compile(r"width\s*=\s*device-width", re.IGNORECASE)
# width / min-width in px, not max-width or border-width.
FIXED = re.compile(r"(?<![-.\w])((?:min-)?width)\s*:\s*(\d+(?:\.\d+)?)px", re.IGNORECASE)
# The classic overflow: auto-fit columns that cannot shrink below N px.
STIFF_MINMAX = re.compile(r"repeat\(\s*auto-(?:fit|fill)\s*,\s*minmax\(\s*\d+(?:\.\d+)?px", re.IGNORECASE)
MEDIA = re.compile(r"@media([^{]+)\{", re.IGNORECASE)
COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
GRID_TRACKS = re.compile(r"grid-template-columns\s*:\s*([^;}]+)", re.IGNORECASE)


def _css(theme: str) -> str:
    return (THEMES_ROOT / theme / "styles" / "base.css").read_text(encoding="utf-8")


def _strip(css: str) -> str:
    return COMMENT.sub("", css)


def _min_width_of_media(query: str) -> float | None:
    """Largest min-width in the query, in px (1rem is 16px). None if it has no min-width."""
    largest: float | None = None
    for amount, unit in re.findall(r"min-width\s*:\s*(\d+(?:\.\d+)?)(px|rem|em)\b", query, flags=re.IGNORECASE):
        value = float(amount) * (1 if unit.lower() == "px" else 16)
        largest = value if largest is None else max(largest, value)
    return largest


def _scan_fixed_widths(css: str) -> list[str]:
    """Flag width/min-width over 320px outside desktop-only (min-width) media queries."""
    css = _strip(css)
    problems: list[str] = []
    stack: list[float | None] = []  # media min-width, or None for other blocks
    i = 0
    while i < len(css):
        media = MEDIA.match(css, i)
        if media:
            stack.append(_min_width_of_media(media.group(1)))
            i = media.end()
            continue
        if css[i] == "{":
            stack.append(None)
        elif css[i] == "}":
            if stack:
                stack.pop()
        else:
            token = FIXED.match(css, i)
            if token:
                raw = float(token.group(2))
                desktop = next((m for m in reversed(stack) if m is not None), None)
                if raw > 320 and (desktop is None or desktop <= 320):
                    problems.append(f"{token.group(1)}: {raw:g}px")
                i = token.end()
                continue
        i += 1
    return problems


def _bare_tracks(css: str) -> list[str]:
    """Grid column lists with a bare ``1fr`` (its minimum is the content, so long words widen the page)."""
    found: list[str] = []
    for value in GRID_TRACKS.findall(_strip(css)):
        flat, depth = [], 0
        for char in value:  # drop everything inside minmax(...) / repeat(...) / min(...)
            depth += char == "("
            if depth == 0:
                flat.append(char)
            depth -= char == ")"
        if re.search(r"(?<![\w.-])1fr\b", "".join(flat)):
            found.append(value.strip())
    return found


# -- static checks, every theme ---------------------------------------------------


@pytest.mark.parametrize("theme", THEMES)
def test_theme_base_layout_has_a_viewport_meta(theme: str) -> None:
    text = (THEMES_ROOT / theme / "layouts" / "base.html").read_text(encoding="utf-8")
    match = VIEWPORT.search(text)
    assert match, f"{theme} layouts/base.html has no viewport meta"
    assert DEVICE_WIDTH.search(match.group(0)), f"{theme} viewport meta lacks width=device-width"


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_no_stiff_autofit_minmax(theme: str) -> None:
    found = STIFF_MINMAX.findall(_strip(_css(theme)))
    assert not found, (
        f"{theme} uses repeat(auto-fit, minmax(Npx, …)) which cannot shrink below N px; "
        "write minmax(min(Npx, 100%), 1fr) so the grid reflows at 320 CSS px"
    )


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_no_fixed_widths_on_small_screens(theme: str) -> None:
    problems = _scan_fixed_widths(_css(theme))
    assert not problems, f"{theme} has fixed widths over 320px outside a min-width query: {problems}"


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_no_bare_fr_tracks(theme: str) -> None:
    bare = [v for v in _bare_tracks(_css(theme)) if "subgrid" not in v]
    assert not bare, f"{theme}: write minmax(0, 1fr) instead of a bare 1fr track: {bare}"


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_scrolls_code_and_tables_in_their_own_box(theme: str) -> None:
    css = _strip(_css(theme))
    table = " ".join(re.findall(r"(?<![\w-])table\s*\{([^}]*)\}", css))
    assert "display: block" in table and "overflow-x: auto" in table, (
        f"{theme}: overflow does not apply to display: table, so tables need display: block; overflow-x: auto"
    )
    assert re.search(r"(?<![\w-])pre\b[^{}]*\{[^}]*overflow-x:\s*auto", css), f"{theme}: pre must scroll inside its box"
    assert re.search(r"img\b[^{}]*\{[^}]*max-(?:inline-size|width):\s*100%", css), f"{theme}: images need a max width"


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_collapses_the_menu_without_javascript(theme: str) -> None:
    css = _strip(_css(theme))
    assert re.search(r"__check:checked\s*~[^{]*__panel\s*\{", css), f"{theme}: no :checked ~ panel rule"
    assert re.search(r"__check:focus-visible\s*[~+][^{]*\{[^}]*outline", css), f"{theme}: the toggle shows no keyboard focus"
    assert "@media (max-width" in css


@pytest.mark.parametrize("theme", sorted(STICKY))
def test_sticky_headers_stop_sticking_in_short_viewports(theme: str) -> None:
    css = _strip(_css(theme))
    assert "position: sticky" in css
    assert re.search(r"@media \(max-height:[^)]*\)\s*\{[^}]*header\s*\{\s*position:\s*static", css), (
        f"{theme}: at 400% zoom a sticky header can fill the whole 200px-tall viewport"
    )


def test_every_theme_is_covered() -> None:
    assert len(THEMES) == 5, THEMES  # new bundled themes must be added to these checks on purpose


# -- built pages: the menu markup, English and Persian ----------------------------


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[tuple[str, str], str]:
    from core.bootstrap import bootstrap
    from core.project import Project
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    pages: dict[tuple[str, str], str] = {}
    base = tmp_path_factory.mktemp("responsive")
    with pytest.MonkeyPatch.context() as patch:
        for theme in THEMES:
            for language in ("en", "fa"):
                root = base / f"{theme}-{language}"
                patch.chdir(base)
                scaffold_starter(root, "blog", FileSystemManager(), language=language)
                config_path = root / "config.yaml"
                config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
                config.setdefault("theme", {})["name"] = theme
                config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
                Project(bootstrap(str(config_path))).build()
                pages[(theme, language)] = (root / "output" / "index.html").read_text(encoding="utf-8")
    return pages


@pytest.mark.parametrize("language", ["en", "fa"])
@pytest.mark.parametrize("theme", THEMES)
def test_header_has_a_labelled_no_js_menu_toggle(built: dict[tuple[str, str], str], theme: str, language: str) -> None:
    soup = BeautifulSoup(built[(theme, language)], "html.parser")
    header = soup.find("header")
    assert header is not None
    toggles = header.find_all("input", attrs={"type": "checkbox"})
    assert len(toggles) == 1, "one menu toggle in the header"
    toggle = toggles[0]
    panel = soup.find(id=toggle["aria-controls"])
    assert panel is not None and header in panel.parents, "aria-controls points at a panel inside the header"
    label = header.find("label", attrs={"for": toggle["id"]})
    assert label is not None
    assert label.get_text(strip=True) == ("منو" if language == "fa" else "Menu")
    nav = panel.find("nav")
    assert nav is not None and nav.get("aria-label") and nav.find_all("a"), "the navigation stays inside the panel"
    assert "<script" not in str(header), "the menu works without JavaScript"
    assert soup.find("html")["dir"] == ("rtl" if language == "fa" else "ltr")
