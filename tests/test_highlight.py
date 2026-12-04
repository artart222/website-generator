"""Configurable syntax highlighting: ``markdown.highlight`` (Phase 5)."""

from __future__ import annotations

import multiprocessing
from pathlib import Path

import pytest
import yaml
from core.errors import ConfigError
from processor.highlighting import (
    HighlightSettings,
    highlight_css,
    is_dark_color,
    resolve_highlight,
    style_names,
    validate_highlight_config,
)

from tests.site_factory import THEMES_ROOT, build_site, make_site, page

CAN_FORK = "fork" in multiprocessing.get_all_start_methods()
THEME_NAMES = ["minimal-blog", "editorial-ledger", "midnight-zine", "sunlit-notes", "docs-basic"]
CODE = "```python\ndef greet(name):\n    return f'Hello, {name}'  # hi\n```\n"
CSS_PATH = Path("assets/wg/highlight/highlight.css")


def _site(tmp_path: Path, highlight: dict | None = None, *, theme: str = "minimal-blog", **extra) -> Path:
    config: dict = {"theme": {"name": theme}}
    if highlight is not None:
        config["markdown"] = {"highlight": highlight}
    config.update(extra)
    return make_site(tmp_path / "site", config, {"source/blog/code.md": page("Code", CODE, date="2026-01-03")})


def _build(root: Path, monkeypatch) -> Path:
    monkeypatch.chdir(root)
    build_site(root)
    return root / "output"


def _post(output: Path) -> str:
    return (output / "blog" / "code" / "index.html").read_text(encoding="utf-8")


# -- configuration ------------------------------------------------------------


def test_good_settings_are_accepted_and_empty_values_mean_the_theme_default():
    assert validate_highlight_config(None) == {}
    assert validate_highlight_config({"style": "", "dark_style": None}) == {}
    cleaned = validate_highlight_config(
        {"enabled": False, "style": "monokai", "dark_style": "dracula", "appearance": "auto", "line_numbers": True}
    )
    assert cleaned["style"] == "monokai" and cleaned["appearance"] == "auto"


@pytest.mark.parametrize("key", ["style", "dark_style"])
def test_an_unknown_style_lists_the_valid_ones(key):
    with pytest.raises(ValueError, match=f"markdown.highlight.{key}") as caught:
        validate_highlight_config({key: "no-such-style"})
    message = str(caught.value)
    assert "'no-such-style'" in message and "Valid styles:" in message
    assert all(name in message for name in ("monokai", "github-dark", "solarized-light"))


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ({"colour": "x"}, "Unknown markdown.highlight setting"),
        ({"line_numbers": "yes"}, "must be true or false"),
        ({"enabled": 1}, "must be true or false"),
        ({"appearance": "sepia"}, "light, dark, auto"),
        ("monokai", "must be a mapping"),
    ],
)
def test_other_bad_settings_are_refused(value, message):
    with pytest.raises(ValueError, match=message):
        validate_highlight_config(value)


def test_a_bad_style_fails_config_validation_before_the_build(tmp_path, monkeypatch):
    from core.config import Config

    root = _site(tmp_path, {"style": "neon"})
    config = Config()
    config.load(root / "config.yaml")
    with pytest.raises(ConfigError, match="Unknown Pygments style 'neon'.*Valid styles:.*monokai"):
        config.validate()


def test_the_default_config_validates_and_has_the_block(tmp_path):
    from core.config import DEFAULT_SETTINGS, Config

    assert DEFAULT_SETTINGS["markdown"]["highlight"]["enabled"] is True
    config = Config()
    config.load(_site(tmp_path) / "config.yaml")
    config.validate()
    assert config.get("markdown.highlight.line_numbers") is False


def test_colours_decide_light_or_dark():
    assert is_dark_color("#1e2127") and is_dark_color("#000") and is_dark_color("#090d16")
    assert not is_dark_color("#f8fafc") and not is_dark_color("#fff")
    assert not is_dark_color("rgb(0,0,0)") and not is_dark_color(None)


# -- theme defaults and config override -------------------------------------


def test_every_theme_default_is_a_real_pygments_style():
    valid = set(style_names())
    for name in THEME_NAMES:
        manifest = yaml.safe_load((THEMES_ROOT / name / "theme.yaml").read_text(encoding="utf-8"))
        pair = manifest["highlight"]
        assert {pair["style"], pair["dark_style"]} <= valid, name


EXPECTED = {
    "minimal-blog": ("dark", "one-dark"),
    "midnight-zine": ("dark", "dracula"),
    "editorial-ledger": ("light", "solarized-light"),
    "sunlit-notes": ("light", "gruvbox-light"),
    "docs-basic": ("light", "default"),
}


@pytest.mark.parametrize("theme", THEME_NAMES)
def test_each_theme_provides_its_own_default(tmp_path, monkeypatch, theme):
    output = _build(_site(tmp_path, theme=theme), monkeypatch)
    appearance, style = EXPECTED[theme]
    css = (output / CSS_PATH).read_text(encoding="utf-8")
    assert f"/* Pygments style: {style}" in css
    assert (appearance == "dark") == ("(dark)" in css)
    assert 'class="codehilite"' in _post(output)


def test_config_overrides_the_theme(tmp_path, monkeypatch):
    output = _build(_site(tmp_path, {"dark_style": "monokai"}), monkeypatch)
    css = (output / CSS_PATH).read_text(encoding="utf-8")
    assert "Pygments style: monokai (dark)" in css and "one-dark" not in css
    assert "#272822" in css  # monokai's background


def test_a_light_palette_on_a_dark_theme_gets_the_light_style(tmp_path, monkeypatch):
    root = _site(tmp_path)
    (root / "theme.settings.yaml").write_text(
        yaml.safe_dump({"tokens": {"colors": {"bg": "#ffffff", "surface": "#ffffff"}}}), encoding="utf-8"
    )
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config["theme"]["settings"] = "./theme.settings.yaml"
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    css = (_build(root, monkeypatch) / CSS_PATH).read_text(encoding="utf-8")
    assert "Pygments style: default" in css and "(dark)" not in css


# -- output ----------------------------------------------------------------------


def test_the_css_is_written_scoped_and_linked_from_every_page(tmp_path, monkeypatch):
    output = _build(_site(tmp_path), monkeypatch)
    css = (output / CSS_PATH).read_text(encoding="utf-8")
    assert ".codehilite .k {" in css and ".codehilite {" in css
    assert "\n.k {" not in css  # every rule is scoped to the class
    for page_file in ("index.html", "about/index.html", "blog/code/index.html", "blog/index.html"):
        html = (output / page_file).read_text(encoding="utf-8")
        assert '<link rel="stylesheet" href="/assets/wg/highlight/highlight.css">' in html, page_file
    assert '<span class="k">def</span>' in _post(output)


def test_the_link_follows_base_path(tmp_path, monkeypatch):
    root = _site(tmp_path)
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config["site"]["base_path"] = "/docs"
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    output = _build(root, monkeypatch)
    assert 'href="/docs/assets/wg/highlight/highlight.css"' in _post(output)


def test_disabled_runs_no_codehilite_and_writes_no_css(tmp_path, monkeypatch):
    output = _build(_site(tmp_path, {"enabled": False}), monkeypatch)
    post = _post(output)
    assert not (output / "assets" / "wg" / "highlight").exists()
    assert "highlight.css" not in post and "codehilite" not in post
    assert '<pre><code class="language-python">' in post
    assert '<span class="k">' not in post


def test_the_dark_style_is_emitted_for_auto_appearance(tmp_path, monkeypatch):
    output = _build(
        _site(tmp_path, {"appearance": "auto", "style": "friendly", "dark_style": "dracula"}), monkeypatch
    )
    css = (output / CSS_PATH).read_text(encoding="utf-8")
    assert "Pygments style: friendly */" in css and "Pygments style: dracula, in dark mode" in css
    assert "@media (prefers-color-scheme: dark) {" in css
    assert ':root:not([data-theme="light"]) .codehilite .k' in css
    assert ':root[data-theme="dark"] .codehilite .k' in css
    # The light rules are the unconditional ones.
    assert css.index("friendly */") < css.index("@media (prefers-color-scheme: dark)")


def test_light_and_dark_only_themes_emit_a_single_style():
    light = highlight_css(HighlightSettings(style="friendly", dark_style="dracula", appearance="light"))
    dark = highlight_css(HighlightSettings(style="friendly", dark_style="dracula", appearance="dark"))
    assert "friendly" in light and "dracula" not in light and "@media" not in light
    assert "dracula" in dark and "friendly" not in dark and "@media" not in dark


def test_line_numbers(tmp_path, monkeypatch):
    plain = _build(_site(tmp_path / "a"), monkeypatch)
    numbered = _build(_site(tmp_path / "b", {"line_numbers": True}), monkeypatch)
    assert "linenos" not in _post(plain)
    assert "codehilitetable" not in (plain / CSS_PATH).read_text(encoding="utf-8")
    post = _post(numbered)
    assert 'class="linenos"' in post and "codehilitetable" in post
    assert "td.linenos" in (numbered / CSS_PATH).read_text(encoding="utf-8")


def test_a_single_block_can_ask_for_numbers_when_the_site_does_not(tmp_path, monkeypatch):
    block = '``` { .python linenums="1" }\nx = 1\ny = 2\n```\n'
    root = make_site(tmp_path / "site", {}, {"source/blog/code.md": page("Code", block, date="2026-01-03")})
    assert 'class="linenos"' in _post(_build(root, monkeypatch))


def test_the_css_does_not_depend_on_page_content(tmp_path, monkeypatch):
    with_code = _build(_site(tmp_path / "a"), monkeypatch)
    root = make_site(tmp_path / "b" / "site", {}, {})
    without = _build(root, monkeypatch)
    assert (with_code / CSS_PATH).read_bytes() == (without / CSS_PATH).read_bytes()


# -- builds ----------------------------------------------------------------------


def _many_pages(root: Path, count: int = 12) -> dict[str, str]:
    return {
        f"source/blog/code-{index:02d}.md": page(f"Code {index}", CODE, date=f"2026-02-{index + 1:02d}")
        for index in range(count)
    }


def _snapshot(output: Path) -> dict[str, bytes]:
    return {p.relative_to(output).as_posix(): p.read_bytes() for p in sorted(output.rglob("*")) if p.is_file()}


@pytest.mark.parametrize("mode", ["thread", pytest.param("process", marks=pytest.mark.skipif(not CAN_FORK, reason="no fork"))])
def test_parallel_builds_highlight_like_a_serial_build(tmp_path, monkeypatch, mode):
    settings = {"markdown": {"highlight": {"dark_style": "nord", "line_numbers": True}}}
    root = make_site(tmp_path / "site", settings, _many_pages(tmp_path))
    serial = _snapshot(_build(root, monkeypatch))
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config["build"].update({"workers": 4, "parallel_mode": mode})
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    parallel = _snapshot(_build(root, monkeypatch))
    assert serial.keys() == parallel.keys()
    assert [name for name in serial if serial[name] != parallel[name]] == []
    assert b'class="linenos"' in serial["blog/code-3/index.html"]
    assert b"nord" in serial[CSS_PATH.as_posix()]


def test_an_incremental_rebuild_follows_a_style_change(tmp_path, monkeypatch):
    root = _site(tmp_path, {"dark_style": "monokai"})
    config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
    config["build"]["incremental"] = True
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    output = _build(root, monkeypatch)
    assert "monokai" in (output / CSS_PATH).read_text(encoding="utf-8")
    config["markdown"]["highlight"]["dark_style"] = "dracula"
    config["markdown"]["highlight"]["line_numbers"] = True
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    output = _build(root, monkeypatch)
    css = (output / CSS_PATH).read_text(encoding="utf-8")
    assert "dracula" in css and "monokai" not in css
    assert 'class="linenos"' in _post(output)
    # Turning it off removes the stylesheet again (it is no longer an output).
    config["markdown"]["highlight"]["enabled"] = False
    (root / "config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    output = _build(root, monkeypatch)
    assert not (output / CSS_PATH).exists() and "codehilite" not in _post(output)


def test_the_opt_in_jinja_engine_links_the_stylesheet_too(tmp_path, monkeypatch):
    root = _site(tmp_path, {"dark_style": "nord"}, build={"template_engine": "jinja"})
    output = _build(root, monkeypatch)
    assert '<link rel="stylesheet" href="/assets/wg/highlight/highlight.css">' in _post(output)
    assert "Pygments style: nord" in (output / CSS_PATH).read_text(encoding="utf-8")


def test_resolution_is_pure():
    settings = resolve_highlight({"style": "xcode"}, {"style": "default", "dark_style": "one-dark"}, "#101010")
    assert (settings.style, settings.dark_style, settings.appearance) == ("xcode", "one-dark", "dark")
    broken_theme = resolve_highlight(None, {"style": "not-real"}, None)
    assert broken_theme.style == "default" and broken_theme.appearance == "light"
