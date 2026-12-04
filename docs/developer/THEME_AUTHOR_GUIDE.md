# Theme Author Guide

[فارسی](THEME_AUTHOR_GUIDE.fa.md)

This guide describes how to author a theme package for the website generator.

## Theme structure

A theme package should include:

- `templates/` — Django templates used to render pages
- `styles/` — theme CSS or Tailwind input styles
- `theme.settings.yaml` — optional theme configuration
- `assets/` — static assets copied into the build output

Example structure:

```
themes/my-theme/
  templates/
    base.html
    layouts/
      document.html
      collection.html
  styles/
    tailwind.css
  assets/
    images/
    fonts/
  theme.settings.yaml
```

## Theme settings

`theme.settings.yaml` can define theme-specific defaults, asset paths, and style injection.

Example:

```yaml
theme_name: My Theme
primary_color: #1a202c
extra_css_urls: []
```

## Theme layouts

The generator expects theme layouts to match configured `layout` names.

Common layout names:

- `document`
- `collection`
- `index`
- `product`

Use `base.html` or a shared wrapper template to centralize the page shell and header/footer structure.

### Theme contract and fallback

- **Required:** `layouts/document.html` (and the `base.html` it extends). A theme without a `document` layout fails the build with a clear `TemplateError`.
- **Optional:** every other layout (`collection`, `not_found`, `product`, or any custom name). A layout missing from `theme.yaml` is looked up as `layouts/<name>.html`, first in the theme, then in enabled extensions (`wg-commerce` ships `layouts/product.html`, which extends your `layouts/base.html`). When nobody has it, the page is rendered with `document` and the build logs one warning per missing layout. Switching a store site to a blog or docs theme therefore keeps building. To restyle product pages, add your own `layouts/product.html`; the bundled themes no longer ship one.
- **Blocks:** a block type with no `blocks/<type>.html` template is skipped with a warning.

## Local overrides

Project-specific overrides live in `site-theme/` and take precedence over packaged theme files.

Example override path:

```
site-theme/templates/layouts/document.html
```

## Rendering conventions

- Use the `content` context variable for rendered page HTML
- Use `page_title`, `page_description`, and `page_url` from the generated page context
- Add theme-specific template blocks for optional sections such as `hero`, `sidebar`, or `footer`

### Escaping

Django autoescaping is on for every theme template. Keep it: use `|safe` only for HTML the site author wrote on purpose (`content`, `rendered_blocks`, a rich-text block's `html`). Titles, summaries, navigation labels, product metadata and other front-matter values are plain text and are escaped, both in templates and in the HTML that plugins such as the collection indexer generate.

Commerce UI belongs behind the commerce extension: the collection index shows prices and a "Buy now" link only when `wg-commerce` is enabled and only for product pages.

### Language, direction and localized values

Every template gets `site_language`, `site_direction` (`rtl`/`ltr`),
`site_locale`, `site_digits`, `site_calendar` and `site_currency_display`
from `site.*` in `config.yaml`. Themes must:

- write `<html lang="{{ site_language }}" dir="{{ site_direction }}">` in `layouts/base.html`;
- use CSS logical properties (`padding-inline-start`, `border-inline-start`,
  `inset-inline-end`, `text-align: end`, `float: inline-start`) instead of
  `left`/`right`, so the same stylesheet works right-to-left. A test fails
  on physical `left`/`right` properties in `themes/*/styles`;
- format values with the built-in tags instead of printing them raw:

| Tag / filter | Persian site (`language: fa`) | English site |
| --- | --- | --- |
| `{% format_date page_date %}` | `۱۲ آذر ۱۴۰۵` or `۱۲ آذر ۱۴۰۵، ۱۴:۰۵:۳۰` | `3 December 2026` or with time |
| `<time datetime="{{ page_date\|iso_date }}">` | `2026-12-03` or `2026-12-03T14:05:30` | same |
| `{% format_money page_price page_currency %}` | `۳٬۲۹۰٬۰۰۰ ریال` (IRR shown as rial; `currency_display: toman` is opt-in) | `IRR 3,290,000` |
| `{% format_number value %}` | `۱٬۲۳۴` | `1,234` |
| `{% localize_digits value %}` | `۱۴۰۵` | `1405` |
| `{{ value\|persian_digits }}`, `{{ value\|latin_digits }}` | always convert | |
| `{{ page_date\|jalali }}`, `{{ page_date\|jalali:"en" }}` | `۱۲ آذر ۱۴۰۵`, `12 Azar 1405` | |

Product pages get the raw `page_price` and `page_compare_price` for
`format_money`; `page_price_display` is kept for older themes. These keys
(and `page_currency`, `page_availability_label`) are added by the
`wg-commerce` extension, not by `wg-core`: on a site without commerce they
are not in the context, so guard them with `{% if page_price %}`.

### SEO tags

With the `wg-seo` extension enabled, `seo_head` holds the page's `<title>`,
meta description, canonical link, Open Graph, Twitter, hreflang and JSON-LD
tags (already escaped), and `seo` holds the same data as a dict. Print it in
`layouts/base.html` and keep a fallback for sites without the extension:

```django
{% if seo_head %}{{ seo_head|safe }}
{% else %}<title>{{ page_title }}</title>
<meta name="description" content="{{ page_description }}">
<link rel="canonical" href="{{ page_url }}">
{% endif %}
```

### Listings, tags and feeds

- `layouts/base.html` should print feed links in `<head>`:
  `{% for feed in feed_links %}<link rel="alternate" type="{{ feed.type }}" href="{{ feed.href }}" title="{{ feed.title }}">{% endfor %}`.
- Document layouts get `page_tag_links` and `page_category_links`
  (`[{name, url}]`) for links to tag and category pages.
- Paginated collection, tag and category pages put their page list and a
  `<nav class="pagination">` (with `rel="prev"`/`rel="next"` links) into
  `content`; the `pagination` context variable
  (`{number, total, prev_url, next_url, urls}`) is there for custom markup.
  Tag and category pages use the `collection` layout.

### Translatable strings

Themes must not hard-code UI text. Put every label in `locales/en.json` and
`locales/fa.json` next to `theme.yaml` (flat `{"key": "text"}` objects with
the same keys) and print it with the `t` tag:

```django
<p class="hero__label">{% t "hero.label" %}</p>
<nav aria-label="{% t "nav.primary" %}">...</nav>
{% t "grid.item" number=forloop.counter %}   {# "Module {number}" -> "ماژول ۲" #}
{% t "commerce.buy_now" as buy_label %}
```

Keys shared by all themes (`nav.primary`, `page.not_found`,
`page.return_home`, `footer.generated_with`, `commerce.*`) come from wg's
own catalog (`packages/wg-core/core/locales/`), so a theme only adds its own
keys. Lookups go site language -> primary language -> English -> the key
itself. Numbers passed to `t` use the site's digits. Output is escaped. The
test suite fails when a theme template has literal UI text or a key that is
missing from `en.json` or `fa.json`.

## Search box

When `search.enabled` is on (the default) every page context has
`search_box`: the search island's markup, already escaped. Place it once per
page, usually in the header:

```django
{% if search_box %}{{ search_box|safe }}{% endif %}
```

The same line works in a Jinja theme. The island is hidden until its script
runs, has a visible label, announces the number of results in a live region,
and uses `currentColor` so it follows the theme's colours; restyle it with the
`.wg-search` classes.

## Narrow screens and zoom

Every bundled theme has to reflow at 320 CSS px (a 1280 px window at 400%
zoom) with no sideways scrolling except inside code blocks and tables
(WCAG 1.4.10). The bundled themes share these habits, and
`tests/test_theme_responsive.py` checks them for every theme:

- keep the viewport meta (`width=device-width, initial-scale=1`) in
  `layouts/base.html`;
- collapse the header on narrow screens with a checkbox and a label (no
  JavaScript): the checkbox comes first, the label reads `{% t "nav.menu" %}`
  (Menu / منو), and the navigation and search sit in a panel that
  `:checked ~ …` opens. Show a focus ring on the label with
  `:focus-visible`, and keep the panel `display: contents` on wide screens;
- write grids as `minmax(min(220px, 100%), 1fr)` and single tracks as
  `minmax(0, 1fr)`, never a bare `1fr`, so a long word cannot widen the page;
- let long words and URLs wrap (`overflow-wrap: anywhere` on `main`), scale
  images with `max-inline-size: 100%`, and make `pre` and `table` scroll
  inside their own box (`display: block; overflow-x: auto` for tables);
- use logical properties so Persian (right-to-left) pages mirror;
- a sticky header goes back to `position: static` in short viewports
  (`@media (max-height: 30rem)`), because at 400% zoom the window is only
  200 px tall.

## Code highlighting

The build writes the code colours itself (`assets/wg/highlight/highlight.css`,
scoped to `.codehilite`) and adds the file to the `stylesheets` list, so a
theme must keep looping over `stylesheets` in `layouts/base.html` and should
not ship code colours of its own. Declare the default Pygments styles in
`theme.yaml`; `markdown.highlight` in the site's `config.yaml` overrides them:

```yaml
highlight:
  style: default       # for light backgrounds
  dark_style: one-dark # for dark backgrounds
```

The build picks one by the luminance of the resolved `colors.bg`. Both names
must be Pygments styles (a test checks every bundled theme).

## Assets and static files

Theme `assets/` are copied into the final build output.
Use relative URLs in templates and include assets using the `static` or `asset` helpers provided by the active theme.

## Testing your theme

- Configure the theme name in `config.yaml`
- Run `wg build`
- Confirm rendered pages use the expected theme templates
- Confirm `site-theme/` overrides are applied when present

## Accessibility

Every bundled theme and the studio follow these rules, and a new theme
should too:

- `<html lang="{{ site_language }}" dir="{{ site_direction }}">`, so Persian
  pages are `lang="fa" dir="rtl"`; use CSS logical properties
  (`margin-inline-start`, not `margin-left`).
- The first link in `<body>` is a skip link to `<main id="main-content">`;
  the page has a `<header>`, one `<main>` and a `<footer>`, and every
  `<nav>` has an `aria-label`. The current navigation link has
  `aria-current="page"`.
- The layout prints the page title as the only `<h1>`. The build drops a
  Markdown `# Title` that repeats it and moves the other body headings one
  level down, so the body starts at `<h2>`.
- Images have `alt` (empty for decoration), form controls have a `<label>`,
  links and buttons have text or an `aria-label`, and no `tabindex` is
  above `0`.
- Text, muted text and links reach 4.5:1 contrast on the background and
  surface colours; focus outlines are visible (`:focus-visible`) and reach
  3:1; motion stops under `prefers-reduced-motion`.

Check a built site automatically (it exits with 1 and lists the problems):

```bash
python scripts/check_accessibility.py output/
```

The script does not replace trying the pages with a keyboard and a screen
reader.
