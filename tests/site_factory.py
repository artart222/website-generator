"""Build small throwaway sites for end-to-end tests.

``make_site`` writes a minimal project (config, Markdown, the repo's themes)
into a temp folder, and ``build_site`` builds it through the real pipeline.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
# The bundled themes (the wg-themes package data).
THEMES_ROOT = REPO_ROOT / "packages" / "wg-themes" / "wg_themes" / "themes"


def deep_merge(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def base_config() -> dict[str, Any]:
    return {
        "version": 2,
        "site": {
            "name": "Test Site",
            "base_url": "https://example.com",
            "navigation": [
                {"title": "Home", "type": "index"},
                {"title": "Blog", "collection_index": "blog"},
                {"title": "About", "url": "/about/"},
            ],
        },
        "content": {
            "source_directory": "./source",
            "data_dir": "./source/data",
            "collections": {
                "blog": {
                    "path": "./source/blog",
                    "type": "blog",
                    "model": "post",
                    "route": {"prefix": "blog"},
                    "layout": "document",
                    "index": {
                        "enabled": True,
                        "layout": "collection",
                        "output_path": "blog/index.html",
                        "title": "Blog",
                    },
                },
                "pages": {
                    "path": "./source/pages",
                    "type": "page",
                    "model": "page",
                    "route": {"prefix": ""},
                    "layout": "document",
                },
            },
        },
        "theme": {"name": "minimal-blog"},
        "build": {"output_directory": "./output", "asset_dirs": [], "log_level": 30},
        "extensions": {
            "enabled": ["CollectionIndexerPlugin", "SpecialPagesPlugin", "SitemapPlugin"]
        },
    }


def page(title: str, body: str = "", **front_matter: Any) -> str:
    meta = {"title": title, **front_matter}
    return "---\n" + yaml.safe_dump(meta, allow_unicode=True) + "---\n\n" + body + "\n"


DEFAULT_FILES = {
    "source/pages/index.md": page("Home", "Welcome home.", type="index"),
    "source/pages/about.md": page("About", "About us."),
    "source/blog/first-post.md": page(
        "First Post", "See [about](/about/).", date="2026-01-02"
    ),
}


def make_site(
    root: Path,
    config_overrides: dict[str, Any] | None = None,
    files: dict[str, str] | None = None,
    *,
    with_default_files: bool = True,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(THEMES_ROOT, root / "themes", dirs_exist_ok=True)
    config = deep_merge(base_config(), config_overrides or {})
    (root / "config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    all_files = dict(DEFAULT_FILES) if with_default_files else {}
    all_files.update(files or {})
    for relative, content in all_files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def build_site(root: Path, *, config_name: str = "config.yaml", caplog=None):
    """Build the site at ``root`` (the caller chooses the working directory).

    ``bootstrap`` resets the root logger's handlers, so pass pytest's
    ``caplog`` to capture the build's log records.
    """
    import logging

    from core.bootstrap import bootstrap
    from core.project import Project

    config = bootstrap(str(root / config_name))
    if caplog is not None:
        logging.getLogger().addHandler(caplog.handler)
    try:
        project = Project(config)
        project.build()
    finally:
        if caplog is not None:
            logging.getLogger().removeHandler(caplog.handler)
    return project


def read(root: Path, relative: str) -> str:
    return (root / relative).read_text(encoding="utf-8")


def run_node(
    node: str, code: str, *, env: Mapping[str, str] | None = None, check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run JavaScript with Node from a file, reading its output as UTF-8.

    ``node -e <code>`` puts the whole script on the command line, which Windows
    caps at about 32,000 characters (WinError 206); the bundled islands script is
    longer than that. The default text encoding there is the ANSI code page, not
    UTF-8, so the output encoding is explicit.
    """
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "harness.js"
        script.write_text(code, encoding="utf-8")
        return subprocess.run(
            [node, str(script)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=check,
            env=None if env is None else dict(env),
            timeout=60,
        )
