"""Syntax highlighting for Markdown code blocks (``markdown.highlight``).

``markdown.highlight`` in ``config.yaml`` controls the Pygments highlighting
of fenced and indented code::

    markdown:
      highlight:
        enabled: true          # false: plain <pre><code>, no CSS written
        style: default         # Pygments style for light backgrounds
        dark_style: github-dark   # ... and for dark backgrounds
        appearance: auto       # light | dark | auto (default: from the theme's background)
        line_numbers: false

Every bundled theme declares its own pair and appearance in ``theme.yaml``
(``highlight:``); the site's config overrides it key by key. Whether the page
is light or dark is read from the theme's resolved ``colors.bg`` token (so a
dark preset or a custom palette is followed) unless ``appearance`` is set. The build writes
the CSS for the chosen style(s) to ``assets/wg/highlight/highlight.css`` and
the theme stylesheet list links it, so no hand-made ``code.css`` is needed.

This module does not import Django or the rest of ``core``: the Markdown
processor, the config validator and the build all use it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pygments.formatters.html import HtmlFormatter
from pygments.styles import get_all_styles

CSS_CLASS = "codehilite"
APPEARANCES = ("light", "dark", "auto")
CONFIG_KEYS = ("enabled", "style", "dark_style", "appearance", "line_numbers")
FALLBACK_STYLE = "default"
FALLBACK_DARK_STYLE = "github-dark"
ASSET_DIR = "assets/wg/highlight"
ASSET_NAME = "highlight.css"


@dataclass(frozen=True)
class HighlightSettings:
    """The highlighting settings after theme defaults and config are merged."""

    enabled: bool = True
    style: str = FALLBACK_STYLE
    dark_style: str = FALLBACK_DARK_STYLE
    appearance: str = "light"
    line_numbers: bool = False

    def signature(self) -> dict[str, Any]:
        """A JSON-friendly form for the incremental build signature."""
        return {
            "enabled": self.enabled,
            "style": self.style,
            "dark_style": self.dark_style,
            "appearance": self.appearance,
            "line_numbers": self.line_numbers,
        }


def style_names() -> list[str]:
    """Every Pygments style name that ``style`` / ``dark_style`` accept."""
    return sorted(get_all_styles())


def validate_highlight_config(raw: Any, *, key: str = "markdown.highlight") -> dict[str, Any]:
    """Check the raw ``markdown.highlight`` mapping; return it with empty keys removed.

    Raises :class:`ValueError` with a message that names the key and, for an
    unknown style, lists every valid style.
    """
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError(  # noqa: TRY004 - callers catch ValueError
            f"{key} must be a mapping with the keys: {', '.join(CONFIG_KEYS)}."
        )
    unknown = sorted(str(name) for name in raw if name not in CONFIG_KEYS)
    if unknown:
        raise ValueError(
            f"Unknown {key} setting(s): {', '.join(unknown)}. Valid settings: {', '.join(CONFIG_KEYS)}."
        )
    cleaned: dict[str, Any] = {}
    for name in ("enabled", "line_numbers"):
        if name in raw and raw[name] is not None:
            if not isinstance(raw[name], bool):
                raise ValueError(f"{key}.{name} must be true or false (got {raw[name]!r}).")
            cleaned[name] = raw[name]
    for name in ("style", "dark_style"):
        value = raw.get(name)
        if value is None or value == "":
            continue
        if not isinstance(value, str) or value not in set(style_names()):
            raise ValueError(
                f"Unknown Pygments style {value!r} in {key}.{name}. "
                f"Valid styles: {', '.join(style_names())}."
            )
        cleaned[name] = value
    appearance = raw.get("appearance")
    if appearance is not None and appearance != "":
        if appearance not in APPEARANCES:
            raise ValueError(
                f"{key}.appearance must be one of {', '.join(APPEARANCES)} (got {appearance!r})."
            )
        cleaned["appearance"] = appearance
    return cleaned


def is_dark_color(value: Any) -> bool:
    """True when a ``#rgb`` / ``#rrggbb`` colour is dark (relative luminance < 0.5)."""
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        return False
    try:
        red, green, blue = (int(text[i : i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return False
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue < 0.5


def resolve_highlight(
    config_value: Any = None,
    theme_defaults: Mapping[str, Any] | None = None,
    background: Any = None,
) -> HighlightSettings:
    """Merge the hard-coded fallback, the theme's ``highlight:`` and the site config.

    The config wins over the theme, key by key. A theme default that is not a
    valid style (a broken custom theme) falls back instead of failing the build.
    Without an explicit ``appearance`` the page counts as dark when its
    ``background`` colour (the theme's resolved ``colors.bg``) is dark.
    """
    merged: dict[str, Any] = {}
    try:
        merged.update(validate_highlight_config(theme_defaults, key="theme highlight"))
    except ValueError:
        merged = {}
    merged.update(validate_highlight_config(config_value))
    return HighlightSettings(
        enabled=bool(merged.get("enabled", True)),
        style=str(merged.get("style", FALLBACK_STYLE)),
        dark_style=str(merged.get("dark_style", FALLBACK_DARK_STYLE)),
        appearance=str(merged.get("appearance") or ("dark" if is_dark_color(background) else "light")),
        line_numbers=bool(merged.get("line_numbers", False)),
    )


def markdown_extensions(
    defaults: list[str], settings: HighlightSettings | None
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """The Markdown extension list and configs for these settings.

    ``codehilite`` is dropped when highlighting is off. With ``line_numbers``
    off, a single block can still ask for numbers (``linenums="1"``).
    """
    if settings is None:
        return list(defaults), {}
    extensions = [name for name in defaults if name != "codehilite" or settings.enabled]
    configs: dict[str, dict[str, Any]] = {}
    if settings.enabled and "codehilite" in extensions:
        configs["codehilite"] = {
            "css_class": CSS_CLASS,
            "linenums": True if settings.line_numbers else None,
        }
    return extensions, configs


_LAYOUT_CSS = """\
.codehilite {
  direction: ltr;
  text-align: left;
  overflow-x: auto;
  margin: 1.25rem 0;
  padding: 0.9rem 1.1rem;
  border-radius: 0.75rem;
  line-height: 1.55;
}
.codehilite pre {
  margin: 0;
  background: transparent;
  line-height: inherit;
  white-space: pre;
  tab-size: 4;
}
.codehilite code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 0.9em;
}
"""

_LINE_NUMBER_CSS = """\
.codehilite table.codehilitetable {
  border-spacing: 0;
  width: 100%;
}
.codehilite td.linenos {
  padding-right: 1rem;
  text-align: right;
  user-select: none;
  vertical-align: top;
}
.codehilite td.code {
  width: 100%;
}
"""


def _defs(style: str, selector: str) -> str:
    formatter = HtmlFormatter(style=style, cssclass=CSS_CLASS)
    return str(formatter.get_style_defs(selector)).rstrip() + "\n"


def highlight_css(settings: HighlightSettings) -> str:
    """The stylesheet for ``settings`` (deterministic, so builds are reproducible)."""
    root = f".{CSS_CLASS}"
    lines = [
        "/* Syntax highlighting, generated by Website Generator from markdown.highlight. */",
        _LAYOUT_CSS.rstrip(),
    ]
    if settings.line_numbers:
        lines.append(_LINE_NUMBER_CSS.rstrip())
    if settings.appearance == "dark":
        lines.append(f"/* Pygments style: {settings.dark_style} (dark) */")
        lines.append(_defs(settings.dark_style, root).rstrip())
    else:
        lines.append(f"/* Pygments style: {settings.style} */")
        lines.append(_defs(settings.style, root).rstrip())
    if settings.appearance == "auto":
        lines.append(f"/* Pygments style: {settings.dark_style}, in dark mode */")
        automatic = _defs(settings.dark_style, f':root:not([data-theme="light"]) {root}')
        lines.append(
            "@media (prefers-color-scheme: dark) {\n"
            + "".join(f"  {line}\n" if line else "\n" for line in automatic.rstrip().splitlines())
            + "}"
        )
        lines.append("/* ... and when the page sets data-theme=\"dark\" */")
        lines.append(_defs(settings.dark_style, f':root[data-theme="dark"] {root}').rstrip())
    return "\n".join(lines) + "\n"
