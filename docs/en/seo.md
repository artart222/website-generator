# SEO

[فارسی](../fa/seo.md)

## What you get

With the `wg-seo` extension enabled (it is in every starter) each page gets
a title, a meta description, a canonical URL that includes `base_path`,
Open Graph and Twitter card tags, `og:locale` and `hreflang` alternates, and
JSON-LD: `WebSite` on the home page, `BlogPosting` for posts, `Product` with
an `Offer` (price in rial) when `wg-commerce` is on, and a `BreadcrumbList`.
The build also writes `robots.txt` pointing at the sitemap.

## Site-wide settings

```yaml
seo:
  title_template: "{title} | {site}"
  default_description: Handmade gifts from small workshops.
  default_image: /assets/share.png
  twitter: {site: "@handle"}
  alternates: {en: "https://en.example.com"}
  robots: {disallow: ["/drafts/"]}
```

## Per-page settings

```yaml
---
title: Saffron gift box
description: Pure Qaenat saffron in a hand-painted box.
image: /assets/saffron.jpg
translations: {en: /en/saffron-gift-box/}
seo: {title: Saffron gift box, type: product}
noindex: false
---
```

`noindex: true` adds a `robots` noindex tag and leaves the page out of the
sitemap.

## In your own theme

Print everything with one line in `base.html`:

```django
{% if seo_head %}{{ seo_head|safe }}{% else %}<title>{{ page.title }}</title>{% endif %}
```
