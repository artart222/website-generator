"""RSS and Atom feeds; see :mod:`core.feeds` for the settings."""

from __future__ import annotations

from pathlib import Path

from core.config import Config
from core.feeds import write_feeds
from core.site import Site

from .base_plugin import BasePlugin


class FeedPlugin(BasePlugin):
    """Writes ``feed.xml`` (RSS 2.0) and ``atom.xml`` (Atom 1.0) after the build."""

    def after_build(self, **kwargs) -> None:
        site: Site | None = kwargs.get("site")
        config: Config | None = kwargs.get("config")
        if site is None or config is None:
            return
        output_dir = Path(config.get("build.output_directory", "./output"))
        for path in write_feeds(site.get_pages(), config, output_dir):
            self.logger.info("Wrote feed %s", path)
