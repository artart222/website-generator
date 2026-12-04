"""Static checks that bundled themes can reflow on a narrow screen (WCAG 1.4.10).

No browser is required: we look at each theme's ``base.html`` and CSS. The
script ``scripts/check_accessibility.py`` also requires a viewport meta tag
on built HTML.
"""

from __future__ import annotations

import re

import pytest

from tests.site_factory import THEMES_ROOT

THEMES = sorted(p.name for p in THEMES_ROOT.iterdir() if (p / "theme.yaml").exists())

VIEWPORT = re.compile(
    r'<meta\s+[^>]*name=["\']viewport["\'][^>]*>',
    re.IGNORECASE,
)
DEVICE_WIDTH = re.compile(r"width\s*=\s*device-width", re.IGNORECASE)
# width / min-width in px, not max-width or border-width.
FIXED = re.compile(
    r"(?<![-.\w])((?:min-)?width)\s*:\s*(\d+(?:\.\d+)?)px",
    re.IGNORECASE,
)
# The classic overflow: auto-fit columns that cannot shrink below N px.
STIFF_MINMAX = re.compile(
    r"repeat\(\s*auto-(?:fit|fill)\s*,\s*minmax\(\s*\d+(?:\.\d+)?px",
    re.IGNORECASE,
)
MEDIA = re.compile(r"@media([^{]+)\{", re.IGNORECASE)
COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)


def _strip(css: str) -> str:
    return COMMENT.sub("", css)


def _min_width_of_media(query: str) -> float | None:
    """Largest min-width in the query, in px (1rem ≈ 16px). None if not a min-width query."""
    largest: float | None = None
    for amount, unit in re.findall(
        r"min-width\s*:\s*(\d+(?:\.\d+)?)(px|rem|em)\b", query, flags=re.IGNORECASE
    ):
        value = float(amount)
        if unit.lower() != "px":
            value *= 16
        largest = value if largest is None else max(largest, value)
    return largest


def _scan_fixed_widths(css: str) -> list[str]:
    """Flag width/min-width over 320px outside desktop-only (min-width) media queries."""
    css = _strip(css)
    problems: list[str] = []
    i = 0
    stack: list[float | None] = []  # media min-width, or None for other blocks
    # Walk @media and rules with a simple brace counter.
    length = len(css)
    while i < length:
        media = MEDIA.match(css, i)
        if media:
            stack.append(_min_width_of_media(media.group(1)))
            i = media.end()
            continue
        if css[i] == "{":
            stack.append(None)
            i += 1
            continue
        if css[i] == "}":
            if stack:
                stack.pop()
            i += 1
            continue
        token = FIXED.match(css, i)
        if token:
            prop, raw = token.group(1), float(token.group(2))
            # Innermost media min-width, if any.
            desktop = next((m for m in reversed(stack) if m is not None), None)
            if raw > 320 and (desktop is None or desktop <= 320):
                snippet = css[max(0, i - 20) : i + 40].replace("\n", " ")
                problems.append(f"{prop}: {raw:g}px ({snippet.strip()})")
            i = token.end()
            continue
        i += 1
    return problems


@pytest.mark.parametrize("theme", THEMES)
def test_theme_base_layout_has_a_viewport_meta(theme: str) -> None:
    text = (THEMES_ROOT / theme / "layouts" / "base.html").read_text(encoding="utf-8")
    match = VIEWPORT.search(text)
    assert match, f"{theme} layouts/base.html has no viewport meta"
    assert DEVICE_WIDTH.search(match.group(0)), f"{theme} viewport meta lacks width=device-width"


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_no_stiff_autofit_minmax(theme: str) -> None:
    css = (THEMES_ROOT / theme / "styles" / "base.css").read_text(encoding="utf-8")
    found = STIFF_MINMAX.findall(_strip(css))
    assert not found, (
        f"{theme} uses repeat(auto-fit, minmax(Npx, …)) which cannot shrink below N px; "
        "write minmax(min(Npx, 100%), 1fr) so the grid reflows at 320 CSS px"
    )


@pytest.mark.parametrize("theme", THEMES)
def test_theme_css_has_no_fixed_widths_on_small_screens(theme: str) -> None:
    css = (THEMES_ROOT / theme / "styles" / "base.css").read_text(encoding="utf-8")
    problems = _scan_fixed_widths(css)
    assert not problems, f"{theme} has fixed widths over 320px outside a min-width query: {problems}"
