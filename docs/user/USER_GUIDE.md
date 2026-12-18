# User Guide

[فارسی](USER_GUIDE.fa.md)

This guide is for people using the generator to build a site. It focuses on the current workflow, current config format, and the current theme system.

## What You Get

1. A static website generated into `output/`
2. Markdown content with YAML front matter
3. Collection-based routing for pages like blogs, docs, or shop items
4. Theme packages with project-level overrides
5. Optional JSON export and Tailwind build, plus frontend islands for interactive parts

## Documentation

See the companion guides in `docs/` for extension authors, theme authors, runtime integration, migration planning, and release readiness.

## Prerequisites

1. Python 3.12+
2. Install the project (monorepo — installs all workspace packages in editable mode):

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python scripts/install_editable.py
```

This installs `wg-contracts`, `wg-themes`, `wg-core`, `wg-commerce`, `wg-runtime`, `wg-studio` and the root `website-generator` CLI. A plain `pip install -e .` will not work until those packages are installed; they are not published to PyPI.

3. Optional for the Tailwind build:
   the standalone Tailwind CLI (no Node.js needed), or Node.js and npm

If you do not want to install the CLI entry point, you can run the same commands with `python cli.py ...`.

## Quick Start

Build the sample site already included in this repository:

```bash
wg build
wg serve --build-first
```

Open:

```text
http://127.0.0.1:8000/
```

Rebuild automatically while editing:

```bash
wg watch
```

## Start a New Site

Create a new project scaffold:

```bash
wg init my-site
cd my-site
wg build
wg serve --build-first
```

The scaffold creates:

1. `config.yaml`
2. `theme.settings.yaml`
3. `source/index.md`
4. `source/blogs/hello-world.md`
5. `site-theme/`

## CLI Workflow

Build the site:

```bash
wg build
```

Serve the generated output:

```bash
wg serve --build-first
```

Watch content, theme files, and config for changes:

```bash
wg watch
```

Check the built site for broken links, missing images and images without alt
text (it builds first; `--no-build` checks the existing output, `--strict` also
fails on warnings, `--json` prints a machine-readable report):

```bash
wg check
```

Launch the Django runtime companion:

```bash
wg runtime django
```

## Creating Content Files

Create content files:

```bash
wg new page "About"
wg new post "Release Notes"
wg new post "Version 1.0" --slug version-1-0
```

Theme utilities:

```bash
wg theme inspect
wg theme create my-theme
wg theme eject partials/header.html
```

## Content Files

Content is usually written as Markdown with YAML front matter.

Use descriptive alt text for meaningful images, for example
`![Wind speed across the site](wind-map.png)`. While converting Markdown,
`wg build` warns about each raw HTML `<img>` tag that has no `alt`
attribute, giving the source path, the line in the converted HTML and the
image URL. The warning does not stop the build, and `wg check` applies the
same rule to the built site. An empty `alt=""` marks an image as decorative
on purpose, so it stays quiet, and so do `role="presentation"` and
`role="none"`. Markdown image syntax always produces an `alt` attribute
(`![](divider.svg)` becomes `alt=""`), so use `alt=""` only for images
that really are decorative.

Example page:

```md
---
title: My First Post
summary: Intro post
date: 2026-03-22
type: blog
layout: document
tags:
  - python
  - static-sites
blocks:
  - type: hero
    content:
      title: Welcome
      text: This section is rendered before the Markdown body.
---

# Hello world

This is my first post.
```

Useful front matter fields:

1. `title`
2. `slug`
3. `summary`
4. `description`
5. `date` (a calendar date `2026-12-03`, or a datetime with seconds such as `2026-12-03 14:05:30` or ISO 8601 `2026-12-03T14:05:30+03:30`)
6. `type`
7. `layout`
8. `draft`
9. `tags`
10. `blocks`

Notes:

1. `draft: true` skips the page during the build
2. If `type` is missing, the collection default is used
3. If `slug` is missing, one is generated from the title
4. `layout` usually maps to a theme layout such as `document` or `collection`
5. `date` may include a time of day (`2026-12-03 14:05:30` or ISO 8601 with a timezone). Date-only values are treated as the start of that day. Listings, feeds and the sitemap use this datetime; two posts on the same second are ordered by title, then file path.

## Collections

Collections tell the generator where content lives and how it should route.

Example:

```yaml
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route:
        prefix: blog
      layout: document
      index:
        enabled: true
        layout: collection
        output_path: blog/index.html
        title: Blog
    pages:
      path: ./source
      type: page
      route:
        prefix: ""
      layout: document
```

With that setup:

1. Blog posts render to `output/blog/<slug>/index.html`
2. The blog landing page renders to `output/blog/index.html`
3. A page with `type: index` becomes the site homepage at `output/index.html`

## Incremental Builds

Set `build.incremental: true` to keep the output folder between builds and
re-render only what changed. The build stores its manifest in
`output/.wg-build-cache.json`.

- Editing the body of a page re-renders that page only.
- Adding, removing or renaming a page, or changing a title, date, summary,
  tag or category, re-renders every page (navigation and listings may show
  it).
- Changing `config.yaml`, the theme settings, any template, partial or
  block, a translation catalog (`locales/`), a site data file, or upgrading
  wg re-renders everything.
- Pages and `data/` JSON files that the build no longer produces (a deleted
  post, a changed slug) are deleted from the output folder, and empty
  folders are removed. Nothing outside the output folder is ever touched.

Assets are copied on every build; a deleted asset file stays in the output
folder until the next full build (`build.incremental: false`).

## Pagination, Tags, Categories and Feeds

- **Pagination.** A collection index shows 10 entries per page:
  `/blog/`, `/blog/page/2/`, ... Change it with `index.per_page` in the
  collection (`0` turns pagination off). Entries are ordered newest first;
  entries with a later time of day come first even on the same calendar
  date. Date-only values count as the start of that day. Only when the
  datetime is exactly the same does the title (then the file path) break
  the tie, so the order is the same on every computer.
- **Tags and categories.** With `TaxonomyPlugin` in `plugins`, every value
  of `tags:` and `categories:` (or `category:`) in front matter gets a page
  listing its posts (`/tags/python/`, `/tags/طراحی/`, `/categories/notes/`)
  and there is an overview at `/tags/` and `/categories/`. Posts link to
  their tags and categories. Settings:

  ```yaml
  taxonomies:
    tags: {enabled: true, route: tags, per_page: 10}
    categories: {enabled: true, route: categories, per_page: 10}
  ```

- **RSS and Atom.** With `FeedPlugin` in `plugins`, the build writes
  `feed.xml` (RSS 2.0) and `atom.xml` (Atom) with the 20 newest dated posts
  of every `type: blog` collection, and every page links them in its
  `<head>` so feed readers find them. Feed dates come from the posts, so
  rebuilding gives the same files.

  ```yaml
  feeds:
    rss: feed.xml        # "" to skip
    atom: atom.xml       # "" to skip
    limit: 20
    collections: []      # default: collections with type: blog
    full_content: false  # true: whole post instead of the summary
  ```

New sites from `wg init` enable both plugins.

## Configuration

The current config format is the nested v1 schema, but `version: 2` is the official default for new projects:

```yaml
version: 2

site:
  name: My Site
  description: Portfolio and blog
  base_url: https://example.com
  base_path: ""          # e.g. /repo for https://user.github.io/repo/
  language: en           # fa for a Persian right-to-left site
  direction: auto        # auto | rtl | ltr
  locale: auto           # auto -> fa-IR for fa, en-US for en
  digits: auto           # auto | persian | latin
  calendar: auto         # auto | jalali | gregorian
  currency_display: auto # auto | rial | toman | code (auto: rial for fa)
  font: auto             # auto (Vazirmatn for fa) | vazirmatn | none
  author: Your Name
  navigation:
    - title: Home
      type: index
    - title: Blog
      collection_index: blog

content:
  source_directory: ./source
  data_dir: ./source/data
  slug_style: auto       # auto | unicode | ascii
  collections: {}

theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
  extra_css_urls: []
  extra_js_urls: []

build:
  output_directory: ./output
  asset_dirs:
    - ./source/assets
  template_engine: django
  log_level: 20

extensions:
  enabled: []   # extension packages and plugin classes, in load order

experimental:
  export_data:
    enabled: false
  tailwind:
    enabled: false
    binary: ""          # path to the standalone tailwindcss executable
    allow_npx: false    # npx may download from npm during the build
```

Recommendations:

1. Set `site.base_url` to the full deployed URL so absolute URLs and sitemap output are correct
1. `sitemap.xml` lists every published page sorted by URL, with `<lastmod>` taken from the page's `date` (a date, or a UTC datetime with seconds when the page has a time of day; never the build day, so rebuilding gives the same file). Add `sitemap: false` (or `noindex: true`) to a page's front matter to leave it out, for example order confirmation pages; drafts and the 404 page are never listed.
1. To serve the site under a sub-path (a GitHub Pages project site such as `https://user.github.io/repo/`), set `site.base_path: /repo`, or put the path in `site.base_url` (`https://user.github.io/repo`) and leave `base_path` empty. Every root-relative URL the build writes (pages, navigation, styles, scripts, images, root-relative links in your Markdown, sitemap) then starts with `/repo`. In theme templates use `{% relative_url "/path/" %}` and `{% absolute_url "/path/" %}` instead of writing `/path/` by hand. `wg serve` serves the site at `http://127.0.0.1:8000/repo/`.
1. For a Persian site set `site.language: fa` (or start one with `wg init --language fa`). Every theme then writes `<html lang="fa" dir="rtl">`, shows dates in the Jalali calendar with Persian digits (`۱۲ آذر ۱۴۰۵`), and shows `IRR` prices in rial with Persian digits (`۳٬۲۹۰٬۰۰۰ ریال`; prices stay stored in rial). Set `site.currency_display: toman` to show Toman instead (`۳۲۹٬۰۰۰ تومان`). Each other `auto` value can be overridden, for example `calendar: gregorian` or `digits: latin`. The cart and variant prices in the browser use the same settings.
1. Theme labels (navigation, buttons, "Buy now", 404 text, cart and checkout messages) come from Persian and English catalogs and follow `site.language`. To change a label, add `locales/fa.json` (or `en.json`) next to `config.yaml` with the keys to override, for example `{"commerce.buy_now": "همین حالا بخرید"}`, or set them in `config.yaml` under `site.translations: {fa: {commerce.buy_now: ...}}`. The keys are listed in each theme's `locales/en.json` and in `packages/wg-core/core/locales/en.json`.
1. Persian sites use the Vazirmatn font, served from the site itself (`assets/wg/fonts/vazirmatn/`, SIL Open Font License, the license file is copied with it). Built sites make no requests to Google Fonts, unpkg, jsDelivr or other CDNs, which keeps them fast and working on networks inside Iran. `site.font: auto` (default) enables Vazirmatn for Persian and other Arabic-script languages; set `site.font: vazirmatn` to force it or `none` to use the theme's fonts.
1. Page URLs keep Persian titles readable: `سلام دنیا` becomes `/blog/سلام-دنیا/` instead of a transliteration such as `slm-dny`. Persian slugs drop the zero-width non-joiner, use Persian ی/ک, and use Latin digits. Latin titles keep their ASCII slugs (`Café` -> `cafe`). Set `content.slug_style: ascii` for ASCII-only URLs, or set `slug:` in a page's front matter.
1. Relative paths in `config.yaml` are relative to the folder that holds `config.yaml`, so `wg build --config path/to/site/config.yaml` works from any folder.
2. Prefer the v1 nested keys above for new projects
3. Keep pages and posts in separate collections once the site grows
4. Keep `build.output_directory` inside the project. A full build empties that folder first, so the build refuses an empty value, the project root or any of its parents, your home folder, `/`, and any folder that overlaps an input (`source`, themes, assets, `.git`). A folder outside the project is only accepted with `wg build --force` (also `wg serve --build-first --force` and `wg watch --force`).
5. `content.collections.<name>.index.output_path` and the `source.path` of an external content source must be relative paths. `index.output_path` is resolved inside the output folder and `source.path` inside the project. Values with `..`, absolute paths, and Windows drive or UNC paths are rejected, with an error that names the setting. An absolute `source.path` is always rejected, even when it points inside the project, so write it relative to the project instead. `--force` only allows a `build.output_directory` outside the project; it does not let `index.output_path` or `source.path` leave the output folder or the project.

## Navigation

Navigation is declared in `site.navigation`.

Example:

```yaml
site:
  navigation:
    - title: Home
      type: index
    - title: Blog
      collection_index: blog
    - title: GitHub
      url: https://github.com/example/repo
```

Navigation items resolve in this order:

1. `url`
2. `collection_index`
3. `type`
4. `collection`

## Themes and Overrides

The bundled themes come from the installed `wg-themes` package; your own
themes live in `themes/<theme-name>/` and win over a bundled theme with the
same name.

Each theme provides:

1. Layouts such as `base`, `document`, `collection`, and `not_found`
2. Partials like headers and footers
3. Block templates like `hero`, `gallery`, or `faq`
4. Theme tokens for colors, typography, spacing, and radius
5. Base CSS and optional static assets

Select a theme in `config.yaml`:

```yaml
theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
```

Project-specific theme settings live in `theme.settings.yaml`:

```yaml
preset: default
presets: {}
tokens:
  colors:
    accent: "#0f766e"
stylesheets: []
scripts: []
```

Use `site-theme/` when you want to override packaged theme files without editing the theme itself.

Examples:

1. `site-theme/partials/header.html`
2. `site-theme/layouts/document.html`
3. `site-theme/styles/overrides.css`
4. `site-theme/assets/...`

`wg theme eject <path>` copies a file from the active theme into `site-theme/` so you can start customizing it.

## Assets and Styles

The build copies assets from several places:

1. Theme CSS and theme static assets
2. `styles/`
3. Each directory listed in `build.asset_dirs`
4. Optional override assets in `site-theme/assets`

Theme styles are exposed in templates through `stylesheets`, and scripts through `scripts`.

Example template snippet:

```html
{% for css_path in stylesheets %}
<link rel="stylesheet" href="{{ css_path }}">
{% endfor %}
```

## Data Files

Structured data can live in `content.data_dir`, which defaults to `source/data`.

Supported file types:

1. `.json`
2. `.yaml`
3. `.yml`

Example:

```text
source/data/products/widget.yaml
```

Becomes available to templates as:

```text
site_data["products"]["widget"]
```

## JSON Export

Enable JSON output when you want a headless or hybrid frontend:

```yaml
experimental:
  export_data:
    enabled: true
    output_dir: ./output/data
    include_collections: []
```

This writes:

1. `output/data/site.json`
2. One `page.json` for each generated page

If `include_collections` is non-empty, only those collections are exported.

## llms.txt for AI Agents

AI agents and coding assistants can read a site more easily from a short Markdown
index. Turn on the optional `llms.txt` output (see <https://llmstxt.org/>):

```yaml
llms:
  enabled: true        # writes llms.txt
  full_output: false   # also writes llms-full.txt
```

Both options are off by default, so existing builds do not change.

With `llms.enabled: true`, the build writes `llms.txt` to the output folder:

1. `# ` followed by `site.name` (or `Website Generator` if it is empty)
2. `> ` followed by `site.description` (left out if it is empty)
3. One `## ` section per collection, in `content.collections` order, titled with
   the collection index's `title` when there is one
4. One `- [title](absolute URL): summary` line per page, using `description`
   when the page has no `summary` and leaving out `: ...` when it has neither

The pages are the same ones the search index lists: drafts, the 404 page,
collection indexes, tag and category pages, and pages with `search: false` or
`noindex: true` are left out. Links are absolute and percent-encoded like
`sitemap.xml`, and respect `site.base_url` and `site.base_path`.

With `llms.full_output: true` as well, the build also writes `llms-full.txt`
with the same pages in the same order. Each page starts with a `## title`
heading and its absolute URL, followed by the page's Markdown without its
front matter.

Pages built from front-matter `blocks` (product pages and block-driven
landing pages) also include the readable text of each block, such as
headings, paragraphs, FAQ questions and answers, and action links. Product
pages add the details their layout shows: price, availability, SKU,
description, variants, highlights, shipping, lead time and specifications.
Block HTML is turned into plain text, so no raw HTML tags are written.

## Tailwind CSS

Tailwind support is optional and requires Node.js.

Enable it in `config.yaml`:

```yaml
experimental:
  tailwind:
    enabled: true
    input: ./styles/tailwind.input.css
    output: ./styles/tailwind.css
    config: ./tailwind.config.js
    minify: false
```

The build runs Tailwind and writes the compiled file to `styles/tailwind.css`, which is then copied into the final output.

## Bring your own frontend

The bundled React/Next.js app (`react-app/`) has been removed. Interactive parts of a site use the built-in frontend islands, which are plain JavaScript and need no Node.js: client-side search, and the cart, checkout and order-status islands of the shop.

If you want a separate frontend anyway (for example a React, Vue or Svelte app built with its own tools), the build gives you two pieces:

1. The JSON export (`experimental.export_data`) writes `output/data/site.json` and one `page.json` per page, which your frontend can read.
2. A `custom_framework_target` in `frontend.targets` copies a folder of already built files into a subfolder of the site.

```yaml
experimental:
  export_data:
    enabled: true
    output_dir: ./output/data

frontend:
  targets:
    - type: custom_framework_target
      name: app
      source_dir: ./my-frontend/dist   # built beforehand with your frontend's own tools
      export_subdir: app               # copied to output/app/
```

Build your frontend first, then run `wg build`. The copied files are then available at:

```text
http://127.0.0.1:8000/app/
```

Old configs that still contain `experimental.react` keep working: the key is ignored and the build logs a warning that points here.

## Recommended Workflow

1. Start with `wg init` or the sample repository structure
2. Define collections in `config.yaml`
3. Add Markdown content in `source/`
4. Pick a theme and adjust `theme.settings.yaml`
5. Override only the files you need in `site-theme/`
6. Run `wg watch` while editing
7. Build with `wg build` before deploy

## Common Issues

1. `wg serve` fails because `output/` does not exist
   Run `wg build` first, or use `wg serve --build-first`

2. A navigation link does not render
   Check whether the target page or collection index actually exists

3. Tailwind styles are missing
   Make sure `experimental.tailwind.enabled: true` is set and Node.js is installed

4. Your own frontend is missing from the output
   Check that the `custom_framework_target` entry has a `source_dir` that exists, and that `output/<export_subdir>/` contains the copied files after the build

5. Theme override is ignored
   Check that the override file path inside `site-theme/` matches the theme file path exactly

## Related Docs

1. `README.md` for the fastest overview
2. `docs/developer/DEVELOPER_GUIDE.md` for architecture and extension details
3. `ARCHITECTURE.md` for broader design notes
