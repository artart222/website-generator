"""Official SEO extension.

Per-page ``<title>``, meta description, canonical URL (with
``site.base_path``), Open Graph and Twitter cards, hreflang alternates and
``og:locale``, JSON-LD (WebSite, BlogPosting, Product with offers when
``wg-commerce`` is enabled, BreadcrumbList) and ``robots.txt``. Themes print
the tags with ``{{ seo_head|safe }}``; see :mod:`extensions.wg_seo.seo` for
the settings.
"""

from wg_contracts.extension import BaseExtension


class SeoExtension(BaseExtension):
    name = "wg-seo"

    def register_plugins(self, registry) -> None:
        from .plugin import SeoPlugin

        registry.register("SeoPlugin", SeoPlugin)


def get_extension() -> SeoExtension:
    return SeoExtension()
