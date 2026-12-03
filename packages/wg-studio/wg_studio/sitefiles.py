"""Reading the site's configuration for the studio (no build here)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .site import config_path, site_root


@dataclass
class SiteInfo:
    root: Path
    config_file: Path
    data: dict[str, Any] = field(default_factory=dict)
    error: str = ""

    @property
    def name(self) -> str:
        site = self.data.get("site", {}) if isinstance(self.data.get("site"), dict) else {}
        return str(site.get("name") or self.data.get("site_name") or self.root.name)

    @property
    def language(self) -> str:
        site = self.data.get("site", {}) if isinstance(self.data.get("site"), dict) else {}
        return str(site.get("language") or "en")


def load_site_config() -> SiteInfo:
    """The site's ``config.yaml`` as plain data (``error`` says what is wrong)."""
    path = config_path()
    info = SiteInfo(root=site_root(), config_file=path)
    if not path.is_file():
        info.error = "missing"
        return info
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        info.error = "invalid"
        return info
    info.data = data if isinstance(data, dict) else {}
    return info
