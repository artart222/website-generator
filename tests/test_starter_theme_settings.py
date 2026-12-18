"""The theme.settings.yaml written by `wg init` leaves each theme's own look alone."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pytest
import yaml
from core.starters import STARTER_NAMES

import cli
from tests.site_factory import build_site

THEMES_DIR = Path(__file__).resolve().parents[1] / "packages" / "wg-themes" / "wg_themes" / "themes"
BUNDLED_THEMES = ["minimal-blog", "editorial-ledger", "midnight-zine", "sunlit-notes", "docs-basic"]
TOKEN_VARIABLES = {
    ("colors", "bg"): "--colors-bg",
    ("colors", "accent"): "--colors-accent",
    ("colors", "text"): "--colors-text",
    ("typography", "body-family"): "--typography-body-family",
    ("typography", "heading-family"): "--typography-heading-family",
}


def _init(root: Path, starter: str) -> Path:
    site = root / starter
    assert cli.main(["init", str(site), "--starter", starter]) == 0
    return site


def _set_theme(site: Path, theme: str) -> None:
    config_path = site / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["theme"]["name"] = theme
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _css_variables(site: Path) -> dict[str, str]:
    css = "\n".join(
        path.read_text(encoding="utf-8") for path in sorted((site / "output" / "styles").glob("*.css"))
    )
    return {
        name: value.strip().strip("\"'")
        for name, value in re.findall(r"(--[a-z-]+):\s*([^;]+);", css)
    }


def _normalize(value: object) -> str:
    return str(value).strip().strip("\"'")


@pytest.mark.parametrize("starter", STARTER_NAMES)
def test_init_theme_settings_have_no_active_tokens_or_component_presets(tmp_path, starter):
    site = _init(tmp_path, starter)
    settings = yaml.safe_load((site / "theme.settings.yaml").read_text(encoding="utf-8"))
    assert settings.get("preset", "default") == "default"
    assert not settings.get("tokens"), settings.get("tokens")
    assert not settings.get("presets"), settings.get("presets")


@pytest.mark.parametrize("theme", BUNDLED_THEMES)
@pytest.mark.parametrize("starter", STARTER_NAMES)
def test_init_site_builds_each_bundled_theme_with_its_own_palette(
    tmp_path, monkeypatch, caplog, starter, theme
):
    site = _init(tmp_path, starter)
    _set_theme(site, theme)
    monkeypatch.chdir(site)
    with caplog.at_level(logging.WARNING):
        build_site(site, caplog=caplog)

    assert "Ignoring incompatible theme preset" not in caplog.text

    manifest = yaml.safe_load((THEMES_DIR / theme / "theme.yaml").read_text(encoding="utf-8"))
    variables = _css_variables(site)
    for (group, key), variable in TOKEN_VARIABLES.items():
        expected = _normalize(manifest["tokens"][group][key])
        assert _normalize(variables[variable]) == expected, (starter, theme, variable)
