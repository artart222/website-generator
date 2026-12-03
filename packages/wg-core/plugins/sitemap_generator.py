from datetime import date, datetime
from pathlib import Path
from xml.sax.saxutils import escape

from core.config import Config
from core.routing import to_abs_url
from core.site import Site
from core.urls import base_path_from_config, with_base_path

from .base_plugin import BasePlugin


class SitemapPlugin(BasePlugin):
    """
    Generates sitemap.xml for the site.
    Should be attached to the plugin system.
    """

    def __init__(self, special_types=None):
        super().__init__()

    def after_build(self, **kwargs):
        """
        Called after the site build is complete.
        Generates sitemap.xml for all pages.
        """
        site: Site = kwargs["site"]
        config: Config = kwargs["config"]

        output_dir = Path(config.get("build.output_directory"))

        sitemap_entries = []

        base_url = str(config.get("site.base_url", "")).rstrip("/")
        home_url = with_base_path("/", base_path_from_config(config))

        for page in site.get_pages():
            self.logger.debug(
                f"Processing page for sitemap: {page.title} ({page.get_root_rel_url()})"
            )
            url = page.get_abs_url() or page.get_root_rel_url()
            if base_url and url.startswith("/"):
                url = to_abs_url(base_url, url)

            # <lastmod> is optional in the sitemap protocol. Only emit it when
            # the page carries a real date, so builds stay reproducible (no
            # dependency on the day the build runs).
            page_date = getattr(page, "date", None)
            last_modified = getattr(page, "last_modified", None)
            if page_date:
                lastmod = str(page_date)[:10]
            elif isinstance(last_modified, (date, datetime)):
                lastmod = last_modified.isoformat()[:10]
            else:
                lastmod = ""
            if page.get_root_rel_url() == home_url:
                priority = "1.0"
            else:
                priority = "0.8"

            # Escape URL for XML safety
            url_escaped = escape(url)

            lastmod_line = f"\n    <lastmod>{lastmod}</lastmod>" if lastmod else ""
            sitemap_entries.append(f"""
  <url>
    <loc>{url_escaped}</loc>{lastmod_line}
    <priority>{priority}</priority>
  </url>""")

        sitemap_content = "<?xml version='1.0' encoding='UTF-8'?>\n"
        sitemap_content += (
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        )
        sitemap_content += "\n".join(sitemap_entries)
        sitemap_content += "\n</urlset>"

        # Write sitemap.xml
        sitemap_file = output_dir / "sitemap.xml"
        sitemap_file.write_text(sitemap_content, encoding="utf-8", newline="\n")
