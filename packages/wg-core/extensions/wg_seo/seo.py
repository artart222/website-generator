"""SEO head tags, JSON-LD and robots.txt for the ``wg-seo`` extension.

Everything here is a pure function of the page, its template context and the
site configuration, so it can be tested without a build.

Configuration (all optional)::

    seo:
      title_template: "{title} | {site}"   # the home page shows the site name only
      default_description: ""              # falls back to site.description
      default_image: /assets/share.png     # used when a page has no image
      twitter: {site: "@handle", card: ""} # card: summary / summary_large_image
      json_ld: true
      robots: {enabled: true, disallow: [], file: ""}  # file: copy your own robots.txt
      alternates: {en: "https://en.example.com"}  # same site in other languages

Front matter (all optional)::

    description: Page description        # or summary; else the first words of the body
    image: /assets/cover.png
    noindex: true                        # robots noindex; left out of the sitemap
    translations: {en: /en/about/}       # hreflang alternates of this page
    seo: {title: ..., description: ..., image: ..., canonical: ..., type: ...}
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from core.config import enabled_components
from core.l10n import iso_date
from core.urls import absolute_url, base_path_from_config, encode_url, with_base_path

DESCRIPTION_LIMIT = 160
SEO_DEFAULTS: dict[str, Any] = {
    "title_template": "{title} | {site}",
    "default_description": "",
    "default_image": "",
    "twitter": {"site": "", "card": ""},
    "json_ld": True,
    "robots": {"enabled": True, "disallow": []},
    "alternates": {},
}
OG_LOCALES = {"fa": "fa_IR", "en": "en_US", "ar": "ar_AR", "de": "de_DE", "fr": "fr_FR"}
AVAILABILITY = {
    "in_stock": "https://schema.org/InStock",
    "instock": "https://schema.org/InStock",
    "out_of_stock": "https://schema.org/OutOfStock",
    "sold_out": "https://schema.org/SoldOut",
    "preorder": "https://schema.org/PreOrder",
    "pre_order": "https://schema.org/PreOrder",
    "backorder": "https://schema.org/BackOrder",
    "discontinued": "https://schema.org/Discontinued",
}
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def seo_settings(config: Any) -> dict[str, Any]:
    settings: dict[str, Any] = deepcopy(SEO_DEFAULTS)
    raw = config.get("seo", {}) or {}
    if isinstance(raw, Mapping):
        for key, value in raw.items():
            if isinstance(value, Mapping) and isinstance(settings.get(key), dict):
                settings[key].update(value)
            else:
                settings[key] = value
    return settings


def _truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _fields(page: Any) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    merged.update(getattr(page, "metadata", {}) or {})
    merged.update(getattr(page, "model_data", {}) or {})
    return merged


def plain_text(value: Any) -> str:
    text = html.unescape(_TAG_RE.sub(" ", str(value or "")))
    return _SPACE_RE.sub(" ", text).strip()


def truncate(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,.;:،؛") + "…"


def og_locale(locale_or_language: str) -> str:
    value = str(locale_or_language or "").replace("-", "_")
    if "_" in value:
        lang, region = value.split("_", 1)
        return f"{lang.lower()}_{region.upper()}"
    return OG_LOCALES.get(value.lower(), value.lower())


def is_not_found(page: Any) -> bool:
    rel = str(page.get_root_rel_url() or "")
    return rel.endswith("/404.html") or rel.rstrip("/").endswith("/404")


def is_home(page: Any, config: Any) -> bool:
    home = with_base_path("/", base_path_from_config(config))
    rel = str(page.get_root_rel_url() or "")
    return rel in {home, home + "index.html"} or str(getattr(page, "page_type", "")) in {
        "index",
        "home",
    }


def page_kind(page: Any, config: Any) -> str:
    """``home``, ``article``, ``product`` or ``page``."""
    if is_home(page, config):
        return "home"
    collection_cfg = getattr(page, "collection_config", None) or {}
    model = str(getattr(page, "model_name", "") or "")
    ctype = str(collection_cfg.get("type", "")) if isinstance(collection_cfg, dict) else ""
    if getattr(page, "is_generated", False):
        return "page"
    if model == "product" or ctype == "product":
        return "product"
    if model == "post" or ctype == "blog" or str(getattr(page, "page_type", "")) == "blog":
        return "article"
    return "page"


class SeoBuilder:
    """Builds the SEO data and head HTML for one site configuration."""

    def __init__(self, config: Any) -> None:
        self.config = config
        self.settings = seo_settings(config)
        self.base_url = str(config.get("site.base_url", "") or "")
        self.base_path = base_path_from_config(config)
        self.site_name = str(config.get("site.name", "") or "")
        self.commerce = "wg-commerce" in enabled_components(config)

    # -- urls ----------------------------------------------------------------

    def url(self, value: Any) -> str:
        """Absolute, percent-encoded URL for a root-relative or absolute value."""
        text = str(value or "").strip()
        if not text:
            return ""
        if not re.match(r"^[a-z][a-z0-9+.-]*://", text, re.IGNORECASE):
            if not text.startswith("/"):
                text = "/" + text
            if not (text == self.base_path or text.startswith(self.base_path + "/")):
                text = with_base_path(text, self.base_path)
            text = absolute_url(self.base_url, text)
        return encode_url(text)

    @staticmethod
    def _is_absolute(url: str) -> bool:
        return bool(re.match(r"^https?://", url, re.IGNORECASE))

    # -- data ----------------------------------------------------------------

    def build(self, page: Any, context: Mapping[str, Any]) -> dict[str, Any]:
        fields = _fields(page)
        raw_overrides = fields.get("seo")
        overrides: Mapping[str, Any] = raw_overrides if isinstance(raw_overrides, Mapping) else {}
        kind = page_kind(page, self.config)

        raw_title = str(overrides.get("title") or context.get("page_title") or "")
        if kind == "home" or not raw_title or raw_title == self.site_name:
            title = self.site_name or raw_title
        else:
            template = str(self.settings.get("title_template") or "{title}")
            title = template.replace("{title}", raw_title).replace("{site}", self.site_name)

        description = truncate(
            plain_text(
                overrides.get("description")
                or fields.get("description")
                or fields.get("summary")
                or plain_text(context.get("content", ""))
                or self.settings.get("default_description")
                or self.config.get("site.description", "")
            )
        )

        canonical = self.url(overrides.get("canonical") or page.get_root_rel_url())
        image_value = overrides.get("image") or fields.get("image")
        if not image_value and isinstance(fields.get("images"), list) and fields["images"]:
            image_value = fields["images"][0]
        image = self.url(image_value or self.settings.get("default_image") or "")

        noindex = _truthy(overrides.get("noindex", fields.get("noindex", False))) or is_not_found(
            page
        )
        language = str(context.get("site_language", "") or "en")
        locale = og_locale(str(context.get("site_locale", "") or language))

        alternates = self._alternates(page, fields, language, canonical)
        og_type = str(
            overrides.get("type")
            or {"article": "article", "product": "product"}.get(kind, "website")
        )
        twitter = self.settings.get("twitter") or {}
        card = str(twitter.get("card") or ("summary_large_image" if image else "summary"))

        data: dict[str, Any] = {
            "kind": kind,
            "site_name": self.site_name,
            "title": title,
            "description": description,
            "canonical": canonical,
            "image": image,
            "noindex": noindex,
            "language": language,
            "og_locale": locale,
            "og_type": og_type,
            "alternates": alternates,
            "twitter_card": card,
            "twitter_site": str(twitter.get("site") or ""),
            "published": iso_date(getattr(page, "date", None) or fields.get("date")),
            "modified": iso_date(fields.get("updated") or fields.get("lastmod")),
            "tags": [str(t) for t in (getattr(page, "tags", None) or [])],
        }
        data["json_ld"] = (
            self.json_ld(page, fields, data, context) if _truthy(self.settings.get("json_ld")) else []
        )
        return data

    def _alternates(
        self, page: Any, fields: Mapping[str, Any], language: str, canonical: str
    ) -> list[dict[str, str]]:
        links: dict[str, str] = {}
        site_alternates = self.settings.get("alternates") or {}
        if isinstance(site_alternates, Mapping):
            rel = str(page.get_root_rel_url() or "/")
            if self.base_path and rel.startswith(self.base_path):
                rel = rel[len(self.base_path) :] or "/"
            for lang, root in site_alternates.items():
                links[str(lang)] = encode_url(str(root).rstrip("/") + rel)
        translations = fields.get("translations")
        if isinstance(translations, Mapping):
            for lang, url in translations.items():
                links[str(lang)] = self.url(url)
        if not links:
            return []
        links.setdefault(language, canonical)
        result = [{"hreflang": lang, "href": href} for lang, href in sorted(links.items())]
        result.append({"hreflang": "x-default", "href": links.get("en", canonical)})
        return result

    # -- JSON-LD ---------------------------------------------------------------

    def json_ld(
        self, page: Any, fields: Mapping[str, Any], data: Mapping[str, Any], context: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        home_url = self.url("/")
        graph: list[dict[str, Any]] = []
        kind = data["kind"]
        if kind == "home":
            website: dict[str, Any] = {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": self.site_name,
                "url": home_url,
                "inLanguage": data["language"],
            }
            site_description = str(self.config.get("site.description", "") or "")
            if site_description:
                website["description"] = site_description
            graph.append(website)
        elif kind == "article":
            authors = [str(a) for a in (getattr(page, "author", None) or []) if str(a)]
            if not authors and self.config.get("site.author"):
                authors = [str(self.config.get("site.author"))]
            article: dict[str, Any] = {
                "@context": "https://schema.org",
                "@type": "BlogPosting",
                "headline": str(context.get("page_title", "")),
                "description": data["description"],
                "url": data["canonical"],
                "mainEntityOfPage": data["canonical"],
                "inLanguage": data["language"],
            }
            if data["published"]:
                article["datePublished"] = data["published"]
            if data["modified"] or data["published"]:
                article["dateModified"] = data["modified"] or data["published"]
            if authors:
                article["author"] = [{"@type": "Person", "name": name} for name in authors]
            if data["image"]:
                article["image"] = data["image"]
            if data["tags"]:
                article["keywords"] = ", ".join(data["tags"])
            if self.site_name:
                article["publisher"] = {"@type": "Organization", "name": self.site_name}
            graph.append(article)
        elif kind == "product" and self.commerce:
            graph.append(self._product(fields, data, context))

        crumbs = self._breadcrumbs(page, context)
        if crumbs:
            graph.append(crumbs)
        return graph

    def _product(
        self, fields: Mapping[str, Any], data: Mapping[str, Any], context: Mapping[str, Any]
    ) -> dict[str, Any]:
        product: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": str(context.get("page_title", "")),
            "description": data["description"],
            "url": data["canonical"],
        }
        images = [self.url(i) for i in fields.get("images", []) or [] if i] if isinstance(
            fields.get("images"), list
        ) else []
        if images:
            product["image"] = images
        elif data["image"]:
            product["image"] = data["image"]
        if fields.get("sku"):
            product["sku"] = str(fields["sku"])
        if fields.get("brand"):
            product["brand"] = {"@type": "Brand", "name": str(fields["brand"])}
        price = fields.get("price")
        if price not in (None, ""):
            offer: dict[str, Any] = {
                "@type": "Offer",
                "url": data["canonical"],
                "price": _price(price),
                "priceCurrency": str(fields.get("currency") or "IRR").upper(),
            }
            availability = str(fields.get("availability") or "").strip().lower()
            if availability in AVAILABILITY:
                offer["availability"] = AVAILABILITY[availability]
            product["offers"] = offer
        return product

    def _breadcrumbs(self, page: Any, context: Mapping[str, Any]) -> dict[str, Any] | None:
        if page_kind(page, self.config) == "home" or is_not_found(page):
            return None
        items: list[tuple[str, str]] = [(self.site_name or "Home", self.url("/"))]
        collection_cfg = getattr(page, "collection_config", None) or {}
        index_cfg = collection_cfg.get("index", {}) if isinstance(collection_cfg, dict) else {}
        if (
            isinstance(index_cfg, dict)
            and index_cfg.get("enabled")
            and not getattr(page, "is_generated", False)
        ):
            prefix = str((collection_cfg.get("route") or {}).get("prefix", "") or "").strip("/")
            output_path = str(index_cfg.get("output_path", "") or "")
            index_url = "/" + output_path.removesuffix("index.html") if output_path else (
                f"/{prefix}/" if prefix else ""
            )
            if index_url:
                items.append((str(index_cfg.get("title") or prefix.title()), self.url(index_url)))
        items.append((str(context.get("page_title", "")), self.url(page.get_root_rel_url())))
        return {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": position, "name": name, "item": url}
                for position, (name, url) in enumerate(items, start=1)
            ],
        }


def _price(value: Any) -> str:
    """Schema.org price text: ``3290000`` (not ``3290000.0``), ``12.5``."""
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return str(value)
    if number.is_integer():
        return str(int(number))
    return format(number, "f").rstrip("0").rstrip(".")


# -- rendering -------------------------------------------------------------------------


def _attr(value: Any) -> str:
    return html.escape(str(value), quote=True)


def json_ld_script(payload: Any) -> str:
    """``<script type="application/ld+json">`` with ``</`` escaped so it cannot close early."""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    text = text.replace("</", "<\\/").replace("<!--", "<\\!--")
    return f'<script type="application/ld+json">{text}</script>'


def render_head(data: Mapping[str, Any]) -> str:
    """The ``<head>`` tags for one page (title, meta, links and JSON-LD)."""
    lines = [f"<title>{html.escape(str(data['title']))}</title>"]
    if data["description"]:
        lines.append(f'<meta name="description" content="{_attr(data["description"])}">')
    if data["noindex"]:
        lines.append('<meta name="robots" content="noindex, follow">')
    if data["canonical"]:
        lines.append(f'<link rel="canonical" href="{_attr(data["canonical"])}">')
    for alt in data["alternates"]:
        lines.append(
            f'<link rel="alternate" hreflang="{_attr(alt["hreflang"])}" href="{_attr(alt["href"])}">'
        )
    og = [
        ("og:type", data["og_type"]),
        ("og:title", data["title"]),
        ("og:description", data["description"]),
        ("og:url", data["canonical"] if SeoBuilder._is_absolute(data["canonical"]) else ""),
        ("og:site_name", data.get("site_name", "")),
        ("og:locale", data["og_locale"]),
        ("og:image", data["image"] if SeoBuilder._is_absolute(data["image"]) else ""),
    ]
    for alt in data["alternates"]:
        if alt["hreflang"] not in {"x-default", data["language"]}:
            og.append(("og:locale:alternate", og_locale(alt["hreflang"])))
    if data["og_type"] == "article":
        og.append(("article:published_time", data["published"]))
        og.append(("article:modified_time", data["modified"]))
        og.extend(("article:tag", tag) for tag in data["tags"])
    for prop, value in og:
        if value:
            lines.append(f'<meta property="{prop}" content="{_attr(value)}">')
    twitter = [
        ("twitter:card", data["twitter_card"]),
        ("twitter:site", data["twitter_site"]),
        ("twitter:title", data["title"]),
        ("twitter:description", data["description"]),
        ("twitter:image", data["image"] if SeoBuilder._is_absolute(data["image"]) else ""),
    ]
    for name, value in twitter:
        if value:
            lines.append(f'<meta name="{name}" content="{_attr(value)}">')
    lines.extend(json_ld_script(item) for item in data["json_ld"])
    return "\n  ".join(lines)


def robots_txt(config: Any, *, sitemap: bool) -> str:
    settings = seo_settings(config)
    robots = settings.get("robots") or {}
    lines = ["User-agent: *"]
    disallow = robots.get("disallow") or [] if isinstance(robots, Mapping) else []
    base_path = base_path_from_config(config)
    if disallow:
        lines.extend(f"Disallow: {with_base_path(str(path), base_path)}" for path in disallow)
    else:
        lines.append("Disallow:")
    if sitemap:
        sitemap_url = absolute_url(
            str(config.get("site.base_url", "") or ""), with_base_path("/sitemap.xml", base_path)
        )
        lines.append("")
        lines.append(f"Sitemap: {encode_url(sitemap_url)}")
    return "\n".join(lines) + "\n"
