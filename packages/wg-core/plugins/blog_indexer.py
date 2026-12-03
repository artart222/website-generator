from html import escape
from pathlib import Path

from core.config import Config
from core.page import Page
from core.site import Site
from utils.fs_manager import FileSystemManager

from .base_plugin import BasePlugin


class BlogIndexerPlugin(BasePlugin):
    """
    Plugin that generates a blog index page listing all pages
    whose type contains 'blog'. Adds the index page to the site after build.

    Deprecated: prefer CollectionIndexerPlugin with collections config.
    """

    def __init__(self) -> None:
        super().__init__()

    def after_pages_discovered(self, **kwargs) -> None:
        """
         Generate the blog index page after all pages are built.

        Expected kwargs:
            site (Site): The Site object
            config (Config): The site config object
            fs_manager (FileSystemManager): The site file system manager.
        """
        site: Site = kwargs["site"]
        config: Config = kwargs["config"]
        fs_manager: FileSystemManager = kwargs["fs_manager"]

        blog_pages = [
            p
            for p in site.get_pages()
            if p.get_page_type() is not None and "blog" in p.get_page_type()
        ]

        self.logger.debug(f"Detected blog pages: {blog_pages}")

        # Build simple HTML list
        list_items = "\n".join(
            f"<li><article><a href='{escape(p.get_root_rel_url())}'>"
            f"{escape(p.title)}</a></article></li>"
            for p in blog_pages
        )
        html_list = f"<ul>{list_items}</ul>"

        # Create a new Page object
        self.logger.debug("Generating virtual index page")
        index_page = Page(source_filepath="", config=config, fs_manager=fs_manager)
        index_page.add_metadata(
            {"template": "blog-indexer.html", "title": ["Blog"], "type": "blog-indexer"}
        )
        # NOTE: You should set these properties manually.
        # metadata and object properties are two different things.
        index_page.set_title()
        index_page.set_slug()
        index_page.calculate_output_path(
            Path(config.get("build.output_directory")) / Path("blog-indexer")
        )
        index_page.set_page_type("blog-indexer")
        index_page.set_processed_content(html_list)
        index_page.generate_abs_url()
        index_page.generate_root_rel_url()

        # Add to site pages
        site.add_page(index_page)
