"""Official sitemap extension: enables the built-in SitemapPlugin."""

from wg_contracts.extension import BaseExtension


class SitemapExtension(BaseExtension):
    name = "wg-sitemap"

    def register_plugins(self, registry) -> None:
        from plugins.sitemap_generator import SitemapPlugin

        registry.register("SitemapPlugin", SitemapPlugin)


def get_extension() -> SitemapExtension:
    return SitemapExtension()
