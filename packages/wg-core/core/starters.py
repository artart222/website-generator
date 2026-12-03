from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from textwrap import dedent

from utils.fs_manager import FileSystemManager

# Starters that ship with wg-core: static sites with no shop and no runtime.
CORE_STARTERS = ["blog", "docs", "portfolio"]
# Starters other packages provide through the ``wg.starters`` entry-point
# group, with the extra that installs them.
OPTIONAL_STARTERS = {
    "store": "commerce",
    "store-ir-payments": "commerce",
}
STARTER_NAMES = [*CORE_STARTERS, *OPTIONAL_STARTERS]
STARTER_ENTRY_POINT_GROUP = "wg.starters"


class StarterUnavailable(LookupError):
    """The starter comes from an optional package that is not installed."""


THEME_SETTINGS = dedent(
    """\
    preset: default
    presets:
      header: default
      footer: default
      cards: default
      blog_index: default
      post: default
      buttons: default
    tokens:
      colors:
        bg: "#f8fafc"
        surface: "#ffffff"
        text: "#0f172a"
        muted: "#475569"
        accent: "#0f766e"
        border: "#dbe4ee"
      typography:
        body-family: "'Segoe UI', sans-serif"
        heading-family: "'Georgia', serif"
    stylesheets: []
    scripts: []
    """
)


def scaffold_starter(
    target_dir: Path, starter: str, fs_manager: FileSystemManager, *, language: str = "en"
) -> None:
    starter_files = _with_language(_build_starter_files(starter), language)

    for relative_dir in [
        "source",
        "source/assets",
        "source/data",
        "site-theme",
        "styles",
    ]:
        fs_manager.create_directory(target_dir / relative_dir)

    for relative_path, content in starter_files.items():
        fs_manager.write_file(target_dir / relative_path, content)


def _with_language(files: dict[Path, str], language: str) -> dict[Path, str]:
    """Set ``site.language`` in the starter config (``fa`` -> RTL, Jalali, Toman)."""
    language = (language or "en").strip() or "en"
    config_path = Path("config.yaml")
    config = files.get(config_path)
    if config is None or "\nsite:\n" not in f"\n{config}":
        return files
    updated = dict(files)
    updated[config_path] = f"\n{config}".replace(
        "\nsite:\n", f"\nsite:\n  language: {language}\n", 1
    )[1:]
    return updated


def _entry_point_starter(starter: str) -> Callable[[], dict[Path, str]] | None:
    from importlib import metadata

    for entry_point in metadata.entry_points(group=STARTER_ENTRY_POINT_GROUP):
        if entry_point.name == starter:
            return entry_point.load()  # type: ignore[no-any-return]  # entry point returns the builder
    return None


def starter_builder(starter: str) -> Callable[[], dict[Path, str]]:
    """The function that returns a starter's files.

    Core starters are built in; others come from installed packages
    (``wg-commerce`` provides ``store`` and ``store-ir-payments``).
    """
    builtin = {"blog": _blog_files, "docs": _docs_files, "portfolio": _portfolio_files}
    if starter in builtin:
        return builtin[starter]
    builder = _entry_point_starter(starter)
    if builder is not None:
        return builder
    extra = OPTIONAL_STARTERS.get(starter)
    if extra is not None:
        raise StarterUnavailable(
            f"The '{starter}' starter comes with the shop extension. Install it with:\n"
            f'  pip install "website-generator[{extra}]"'
        )
    raise ValueError(f"Unknown starter: {starter}")


def _build_starter_files(starter: str) -> dict[Path, str]:
    return starter_builder(starter)()


def common_files(config: str) -> dict[Path, str]:
    return {
        Path("config.yaml"): dedent(config).strip() + "\n",
        Path("theme.settings.yaml"): THEME_SETTINGS,
    }


def _blog_files() -> dict[Path, str]:
    files = common_files(
        """
        version: 2
        site:
          name: My Site
          description: A new site powered by wg.
          base_url: http://localhost:8000
          author: Your Name
          navigation:
            - title: Home
              type: index
            - title: Blog
              collection_index: blog
        content:
          source_directory: ./source
          data_dir: ./source/data
          collections:
            blog:
              path: ./source/blogs
              type: blog
              model: post
              route:
                prefix: blog
              layout: document
              index:
                enabled: true
                layout: collection
                title: Blog
            pages:
              path: ./source
              type: page
              model: page
              route:
                prefix: ""
              layout: document
        build:
          output_directory: ./output
          asset_dirs:
            - ./source/assets
          template_engine: django
          log_level: 20
        theme:
          name: minimal-blog
          settings: ./theme.settings.yaml
          site_theme_dir: ./site-theme
        extensions:
          enabled:
            - wg-seo
            - CollectionIndexerPlugin
            - SpecialPagesPlugin
            - PageKeyWordExtractor
            - SitemapPlugin
            - TaxonomyPlugin
            - FeedPlugin
        experimental:
          export_data:
            enabled: false
            output_dir: ./output/data
            include_collections: []
          react:
            enabled: false
            collection: ""
            app_dir: ./react-app
            export_subdir: ""
            base_path: ""
            asset_prefix: ""
          tailwind:
            enabled: false
            input: ./styles/tailwind.input.css
            output: ./styles/tailwind.css
            config: ./tailwind.config.js
            minify: false
        """
    )
    files[Path("source/index.md")] = dedent(
        """\
        ---
        title: Home
        type: index
        layout: document
        ---

        # Welcome

        This is your new static-first site.
        """
    )
    files[Path("source/blogs/hello-world.md")] = dedent(
        """\
        ---
        title: Hello World
        summary: Your first generated post.
        date: 2026-04-04
        type: blog
        layout: document
        ---

        # Hello World

        Start building.
        """
    )
    return files


def _docs_files() -> dict[Path, str]:
    files = common_files(
        """
        version: 2
        site:
          name: Docs Site
          description: Documentation starter.
          base_url: http://localhost:8000
          navigation:
            - title: Home
              type: index
            - title: Docs
              collection_index: docs
        content:
          source_directory: ./source
          data_dir: ./source/data
          collections:
            docs:
              path: ./source/docs
              type: doc
              model: doc
              route:
                prefix: docs
              layout: document
              index:
                enabled: true
                layout: collection
                title: Docs
            pages:
              path: ./source
              type: page
              model: page
              route:
                prefix: ""
              layout: document
        build:
          output_directory: ./output
          asset_dirs:
            - ./source/assets
          template_engine: django
          log_level: 20
        theme:
          name: docs-basic
          settings: ./theme.settings.yaml
          site_theme_dir: ./site-theme
        extensions:
          enabled:
            - wg-seo
            - CollectionIndexerPlugin
            - SpecialPagesPlugin
            - SitemapPlugin
            - TaxonomyPlugin
            - FeedPlugin
        experimental:
          export_data:
            enabled: false
            output_dir: ./output/data
            include_collections: []
          react:
            enabled: false
            collection: ""
            app_dir: ./react-app
            export_subdir: ""
            base_path: ""
            asset_prefix: ""
          tailwind:
            enabled: false
            input: ./styles/tailwind.input.css
            output: ./styles/tailwind.css
            config: ./tailwind.config.js
            minify: false
        """
    )
    files[Path("source/index.md")] = "---\ntitle: Home\ntype: index\nlayout: document\n---\n\n# Docs\n\nStart documenting.\n"
    files[Path("source/docs/getting-started.md")] = "---\ntitle: Getting Started\nsummary: First docs page.\ntype: doc\nlayout: document\n---\n\n# Getting Started\n\nWrite docs here.\n"
    return files


def _portfolio_files() -> dict[Path, str]:
    files = common_files(
        """
        version: 2
        site:
          name: Portfolio
          description: Portfolio starter.
          base_url: http://localhost:8000
          navigation:
            - title: Home
              type: index
        content:
          source_directory: ./source
          data_dir: ./source/data
          collections:
            pages:
              path: ./source
              type: landing
              model: landing
              route:
                prefix: ""
              layout: document
        build:
          output_directory: ./output
          asset_dirs:
            - ./source/assets
          template_engine: django
          log_level: 20
        theme:
          name: editorial-ledger
          settings: ./theme.settings.yaml
          site_theme_dir: ./site-theme
        extensions:
          enabled:
            - wg-seo
            - SpecialPagesPlugin
            - SitemapPlugin
            - TaxonomyPlugin
            - FeedPlugin
        experimental:
          export_data:
            enabled: false
            output_dir: ./output/data
            include_collections: []
          react:
            enabled: false
            collection: ""
            app_dir: ./react-app
            export_subdir: ""
            base_path: ""
            asset_prefix: ""
          tailwind:
            enabled: false
            input: ./styles/tailwind.input.css
            output: ./styles/tailwind.css
            config: ./tailwind.config.js
            minify: false
        """
    )
    files[Path("source/index.md")] = dedent(
        """\
        ---
        title: Home
        type: index
        layout: document
        blocks:
          - type: hero
            content:
              eyebrow: Portfolio
              title: A bold starting point
              text: Tell your story with blocks and Markdown.
        ---

        # Portfolio

        Add projects, services, and case studies.
        """
    )
    return files
