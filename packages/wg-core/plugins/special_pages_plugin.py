from pathlib import Path

from core.page import Page
from core.routing import to_abs_url
from core.site import Site
from core.urls import base_path_from_config, with_base_path

from .base_plugin import BasePlugin


class SpecialPagesPlugin(BasePlugin):
    """
    Adjusts output paths and URLs for special pages like 'home' or 'blog-indexer'.
    Should run after all pages are loaded but before rendering.
    """

    def __init__(self, special_types=None):
        """
        Args:
            special_types: List of page types that should be treated specially.
                           Defaults to ['index', 'blog-indexer'].
        """
        super().__init__()
        self.special_types = special_types or ["index", "blog-indexer"]

    def after_page_parsed(self, **kwargs):
        """
        Modify output paths and URLs for pages of special types.
        """
        site: Site = kwargs["site"]
        output_dir = Path(
            site.config.get(
                "build.output_directory",
                site.config.get("output_directory", "output"),
            )
        )
        base_url = site.config.get(
            "site.base_url",
            site.config.get("base_url", ""),
        ).rstrip("/")
        page: Page = kwargs["page"]

        # for page in site.pages:
        #     page_types = page.get_page_type()
        #     if not page_types:
        #         continue

        page_types = page.get_page_type()
        if not page_types:
            return

        # Check if page has a special type
        for ptype in page_types:
            if ptype not in self.special_types:
                continue

            # Handle home/index page
            if ptype in ["index", "home"]:
                home_url = with_base_path("/", base_path_from_config(site.config))
                page.set_output_path(output_dir / "index.html")
                page.set_rel_url(home_url)
                page.abs_url = to_abs_url(base_url, home_url)

            # Handle blog index page
            # elif ptype == "blog-indexer":
            #     page.set_output_path(output_dir / "blog-indexer" / "index.html")
            #     page.set_rel_url("/blog-indexer/")
            #     page.abs_url = (
            #         f"{base_url}/blog-indexer/" if base_url else "/blog-indexer/"
            #     )

            # Future special types can be added here
            # else:
            #     # Default behavior: use page_type + slug
            #     page.set_output_path(
            #         output_dir / ptype / page.get_slug() / "index.html"
            #     )
            #     page.generate_abs_url()
            #     page.generate_root_rel_url()

            self.logger.info(
                f"Special page handled: {page.title} -> "
                f"{page.get_output_path()} -> {page.get_abs_url()}"
            )
