"""Site and theme settings: ``config.yaml`` (site/theme keys only),
``theme.settings.yaml`` (preset and design tokens) and ``site-theme/``.

Files are rewritten with PyYAML, which does not keep comments, so the
previous version is copied to ``<data dir>/backups/`` before every save.
"""

from __future__ import annotations

import datetime as dt
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from core.content_files import write_text_atomic
from core.theme_locator import available_themes, eject_theme_file, find_theme

from .site import studio_data_dir
from .sitefiles import SiteInfo

HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
# A token is one CSS value: no way to close the declaration or the <style>.
UNSAFE_TOKEN = re.compile(r"[;{}<>\\]|/\*|\*/")
EJECTABLE_SUFFIXES = {".html", ".css", ".js", ".yaml", ".yml", ".json"}


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


@dataclass
class ThemeInfo:
    name: str
    theme_dir: Path | None
    settings_file: Path
    site_theme_dir: Path
    manifest: dict[str, Any] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)

    def token_defaults(self) -> dict[str, dict[str, str]]:
        groups: dict[str, dict[str, str]] = {}
        for group, values in mapping(self.manifest.get("tokens")).items():
            if isinstance(values, dict):
                groups[str(group)] = {str(k): str(v) for k, v in values.items() if not isinstance(v, dict | list)}
        return groups

    def token_values(self) -> dict[str, dict[str, str]]:
        current = self.token_defaults()
        for group, values in mapping(self.settings.get("tokens")).items():
            if isinstance(values, dict) and str(group) in current:
                for key, value in values.items():
                    if str(key) in current[str(group)] and not isinstance(value, dict | list):
                        current[str(group)][str(key)] = str(value)
        return current

    def presets(self) -> list[str]:
        names = list(mapping(self.manifest.get("presets")))
        return names if "default" in names else ["default", *names]

    def overrides(self) -> list[str]:
        if not self.site_theme_dir.is_dir():
            return []
        return sorted(
            p.relative_to(self.site_theme_dir).as_posix() for p in self.site_theme_dir.rglob("*") if p.is_file()
        )

    def ejectable(self) -> list[str]:
        if self.theme_dir is None:
            return []
        taken = set(self.overrides())
        files = []
        for path in sorted(self.theme_dir.rglob("*")):
            rel = path.relative_to(self.theme_dir).as_posix()
            if path.is_file() and path.suffix.lower() in EJECTABLE_SUFFIXES and rel not in taken and rel != "theme.yaml":
                files.append(rel)
        return files


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data if isinstance(data, dict) else {}


def theme_info(site: SiteInfo) -> ThemeInfo:
    root = site.root.resolve()
    theme_cfg = mapping(site.data.get("theme"))
    name = str(theme_cfg.get("name") or "minimal-blog")
    theme_dir = find_theme(name, root)
    settings_file = (root / str(theme_cfg.get("settings") or "./theme.settings.yaml")).resolve()
    site_theme_dir = (root / str(theme_cfg.get("site_theme_dir") or "./site-theme")).resolve()
    manifest = _load_yaml(theme_dir / "theme.yaml") if theme_dir else {}
    return ThemeInfo(name, theme_dir, settings_file, site_theme_dir, manifest, _load_yaml(settings_file))


def themes(site: SiteInfo) -> list[str]:
    return available_themes(site.root.resolve())


def backup(path: Path) -> Path | None:
    """Copy ``path`` to ``<data dir>/backups/<name>.<timestamp>`` before it is rewritten."""
    if not path.is_file():
        return None
    folder = studio_data_dir() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = folder / f"{path.name}.{stamp}"
    shutil.copy2(path, target)
    return target


def write_yaml(path: Path, data: dict[str, Any]) -> None:
    backup(path)
    write_text_atomic(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False))


def save_site_settings(site: SiteInfo, values: dict[str, Any]) -> None:
    """Change only ``site.name/language/direction/currency_display`` and ``theme.name``."""
    data = _load_yaml(site.config_file)
    site_cfg = data.setdefault("site", {})
    if not isinstance(site_cfg, dict):
        site_cfg = data["site"] = {}
    for key in ("name", "language", "direction", "currency_display"):
        if values.get(key) not in (None, ""):
            site_cfg[key] = values[key]
    theme_cfg = data.setdefault("theme", {})
    if not isinstance(theme_cfg, dict):
        theme_cfg = data["theme"] = {}
    if values.get("theme"):
        theme_cfg["name"] = values["theme"]
    write_yaml(site.config_file, data)


def save_theme_settings(info: ThemeInfo, preset: str, tokens: dict[str, dict[str, str]]) -> None:
    """Store the preset and every token that differs from the theme's default."""
    data = _load_yaml(info.settings_file)
    data["preset"] = preset or "default"
    defaults = info.token_defaults()
    stored = mapping(data.get("tokens"))
    for group, values in tokens.items():
        bucket = mapping(stored.get(group))
        for key, value in values.items():
            if value == defaults.get(group, {}).get(key):
                bucket.pop(key, None)
            else:
                bucket[key] = value
        if bucket:
            stored[group] = bucket
        else:
            stored.pop(group, None)
    data["tokens"] = stored
    write_yaml(info.settings_file, data)


def eject(info: ThemeInfo, target: str) -> Path:
    if info.theme_dir is None:
        raise FileNotFoundError(info.name)
    if target not in info.ejectable():
        raise ValueError(target)
    return eject_theme_file(info.theme_dir, info.site_theme_dir, target)


def valid_token(value: str) -> bool:
    return bool(value.strip()) and len(value) <= 200 and not UNSAFE_TOKEN.search(value)
