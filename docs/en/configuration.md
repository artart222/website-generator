# Configuration

[فارسی](../fa/configuration.md)

## The config file

`config.yaml` (with `version: 2`) describes the site, its collections, the
theme, the build and the extensions. Paths are relative to the config file.

```yaml
version: 2
site:
  name: Bazaar Atelier
  language: fa
  base_url: https://example.com
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route: {prefix: blog}
theme:
  name: minimal-blog
build:
  output_directory: ./output
  template_engine: django
```

## Sites under a sub-path (`base_path`)

A GitHub Pages project site lives at `https://you.github.io/repo/`. Set
`site.base_url` to that address (or `site.base_path: /repo`) and every link,
asset, feed and sitemap entry gets the `/repo` prefix. `wg serve` serves the
site under the same prefix so you can check it locally.

## Extensions and plugins

Extensions and plugins are enabled in one ordered list:

```yaml
extensions:
  enabled:
    - wg-commerce
    - wg-seo
    - wg-sitemap
    - TaxonomyPlugin
    - FeedPlugin
```

Built-in plugins are named by class, your own by `module:Class`. The old
top-level `plugins:` key still works but prints a deprecation warning.

## Template engines

**Django templates are the default engine**, and nothing changes for a site
that does not choose another one: every bundled theme, the shop templates
and your own Django themes, overrides and blocks are rendered by Django
exactly as before, including Django features such as `{% with %}`,
`{% spaceless %}` or `{% if items|length > 2 %}`. A default build never
loads the Jinja engine.

Jinja2 is an **opt-in** alternative:

```yaml
build:
  template_engine: jinja   # default: django
```

Jinja2 is installed with `wg-core`, so this setting is all it takes. A theme
declares the engine it was written for in its `theme.yaml` (`engine: django`
when it says nothing):

- a theme written for Jinja (`engine: jinja`) needs
  `build.template_engine: jinja`; the Django engine stops with a clear
  error;
- with `jinja`, templates written for Django still work as long as they use
  the tags wg themes use: as the Jinja engine loads a template it rewrites
  `{% t %}`, `{% relative_url %}` and the other wg tags, `{% load %}`,
  `forloop`, `|default:` and other filters with arguments, `{% cycle %}`,
  `{% empty %}` and `block.super` into Jinja. Every bundled theme gives
  byte-identical HTML with both engines (tested), and your own overrides
  and blocks can be written in Jinja;
- a Django template that uses anything else stops a Jinja build with an
  error that names the file and line. Either build with the default engine
  (remove `build.template_engine` or set it to `django`) or rewrite that
  template in Jinja.

## External content (CMS)

A collection can come from a headless CMS or any JSON API instead of a
folder. Give it a `source` instead of a `path`:

```yaml
content:
  collections:
    news:
      source:
        type: json
        url: https://cms.example.com/api/posts   # or path: ./cms/posts.json
        items: data.posts                         # where the list is in the JSON
        fields: {id: uuid, title: headline, body: content, date: published}
        format: markdown                          # or html
        headers_env: {Authorization: CMS_AUTH}    # header -> environment variable
      route: {prefix: news}
      layout: document
```

Each entry becomes a page like a Markdown file: `fields` maps front-matter
keys (`id`, `title`, `body`, `slug`, `date`, `summary`, `tags`, `author`,
`draft` ...) to entry keys, dotted paths such as `author.name` work, and
`extra_fields: true` copies the other keys as well. `format: html` inserts
the body as is, so use it only with a CMS you trust. Tokens never go in
`config.yaml`: `headers_env` names environment variables (here
`CMS_AUTH="Bearer ..."`). A source that cannot be read stops the build;
`on_error: warn` builds the site without that collection instead. These
collections are edited in the CMS, so the studio does not list them; rebuild
(for example from a CMS webhook that runs `wg build`) to publish changes.
Extensions can add other source types (see the extension author guide).

## Search

Every site gets a search box in the header. The build writes
`search-index.json` (title, address, summary, tags and the start of each
page's text) and a small script with no dependencies that searches it in the
browser, so it works on any static host and under a `base_path`.

```yaml
search:
  enabled: true      # false removes the index, the script and the box
  text_chars: 1500   # how much of each page's text is indexed
```

Add `search: false` to a page's front matter to leave it out; pages with
`noindex: true`, the 404 page, collection indexes and tag pages are never
indexed. The box's texts come from the `search.*` keys of the site's language
and can be changed in `site.translations`.

### Search normalization

Search runs client-side in the browser over `search-index.json` and requires
JavaScript (the search box stays hidden until `search.js` loads). Before
matching, both the query and the indexed page text are normalized with the same
rules in Python (`packages/wg-core/core/search.py`) and JavaScript
(`packages/wg-core/core/static/search/search.js`):

- **NFKC and case folding**: text is Unicode NFKC-normalized and lowercased.
- **Arabic and Persian letter forms**: `ي` and `ى` fold to `ی`, `ك` folds to
  `ک`, `ة` and `ۀ` fold to `ه`, `أ`/`إ`/`آ`/`ٱ` fold to `ا`, and `ؤ` folds to
  `و` (so `مدرسة` matches `مدرسه` and `أحمد` matches `احمد`).
- **Diacritics and tatweel**: Arabic/Persian vowel marks (harakat, superscript
  alef) and tatweel (`ـ`) are stripped (so `كِتَابـ` matches `کتاب`).
- **ZWNJ and direction marks**: the zero-width non-joiner (نیم‌فاصله, U+200C),
  ZWJ, non-breaking space, and RTL/LTR marks become spaces and repeated spaces
  collapse, so `می‌شود` and `می شود` match each other. Client-side search also
  indexes a compact form with spaces collapsed between Persian/Arabic letters
  (and standalone `به` contracted to `ب`), used as a fallback anchored to
  word starts so joined queries such as `میشود`, `کتابها`, `کتابخانه`, and
  `بموقع` match ZWNJ and spaced forms (`می‌شود`, `می شود`, `کتاب‌ها`,
  `کتاب ها`, `کتاب‌خانه`, `به‌موقع`, `به موقع`) in both directions without
  cross-word false positives (for example, `نام` does not match `این امروز`).
- **Digits**: Persian (`۰`–`۹`) and Arabic (`٠`–`٩`) digits convert to ASCII
  digits (`0`–`9`), so `كتاب ۱۴۰۳` finds `کتاب 1403`.

### Search index metadata and filters

Each page entry in `search-index.json` carries core fields (`t` title, `u` URL, `s` summary,
`x` plain text excerpt, and optional `c` collection) plus optional filter metadata
when available:

- `k`: tags list from front matter.
- `cat`: categories list from front matter or model data.
- `jd`: Jalali (Solar Hijri) date (`YYYY-MM-DD` in ASCII digits) derived from the page's
  publication date.
- `p`: product price normalized to Rial for commerce items (`IRR` kept as-is, `IRT` / Toman
  multiplied by 10; non-Rial currencies and non-numeric prices are omitted).

After loading the index, the search island reveals only the filter controls
that have values in the built site (tag, category, Jalali year, and min/max
Rial price), so blogs without products stay uncluttered. Visitors can also
filter without typing a search query.

### Persian search benchmark (vs. Hugo)

Measured on 24 December 2026 against a 25-post mixed corpus (12 Persian,
8 English, 5 mixed) with 32 queries, running each engine's real browser search
module in Node.js (exact match with the expected post set):

| Engine | Version | Exact match | All expected found |
|---|---|---|---|
| Website Generator | `b2b372b` (word-start compact fallback) | **32/32** | **32/32** |
| Website Generator (previous) | `a07a917` (15 Dec 2026) | 29/32 | 29/32 |
| Hugo (built-in search) | `v0.173.0` (`persian:snowball-3.1.0:v1`) | 22/32 | 23/32 |

- **Joined ZWNJ queries (`میشود`, `کتابها`, `بموقع`)**: word-start anchored
  compact matching resolved all 3 misses from the earlier 29/32 run while a
  separate cross-word probe confirmed `نام` does not match `این امروز`.
- **Hugo `v0.173.0`** uses the same `persian:snowball-3.1.0:v1` analyzer as
  `v0.172.3`: it misses ZWNJ/space-vs-joined variants (`q08`–`q11`, `q13`,
  `q15`), returns 3 singular extras on `کتابها` (`q12`), and does not fold
  Persian (`۱۴۰۳`), Arabic (`١٤٠٣`), and ASCII (`1403`) digits together
  (`q25`–`q27`).

Re-checked on 25 December 2026 against Hugo `v0.173.1` (a security release):
the same corpus and queries give the same results, Website Generator 32/32 and
Hugo 22/32 exact (23/32 with all expected posts found), with the same
`persian:snowball-3.1.0:v1` analyzer.

## Code highlighting

Fenced code blocks in Markdown are highlighted at build time with Pygments.
The build writes one stylesheet, `assets/wg/highlight/highlight.css`, scoped to
`.codehilite`, and every bundled theme links it (a custom `base.html` only has
to loop over `stylesheets`, as the bundled ones do). It works with parallel
and incremental builds, with the Jinja engine, and in Studio builds. A site
needs no hand-written code stylesheet.

```yaml
markdown:
  highlight:
    enabled: true          # false: no highlighting, no stylesheet, no link
    style: default         # Pygments style for light backgrounds
    dark_style: github-dark  # Pygments style for dark backgrounds
    line_numbers: false    # true numbers every code block
    appearance: ""         # light, dark or auto; empty = follow the theme
```

Leave `style` and `dark_style` empty to take the theme's pair. Each bundled
theme declares one in its `theme.yaml` (`highlight:`), and anything in
`config.yaml` wins over it:

| Theme | `style` | `dark_style` |
| --- | --- | --- |
| `minimal-blog` | `default` | `one-dark` |
| `midnight-zine` | `friendly` | `dracula` |
| `editorial-ledger` | `solarized-light` | `solarized-dark` |
| `sunlit-notes` | `gruvbox-light` | `gruvbox-dark` |
| `docs-basic` | `default` | `github-dark` |

Themes have one palette, so the build looks at the resolved `colors.bg`: a
light background uses `style`, a dark one uses `dark_style`. With
`appearance: auto` (or a theme whose palette follows `appearance: auto`) both
are written, the dark one under `prefers-color-scheme: dark` and under
`:root[data-theme="dark"]`. Set `appearance: light` or `dark` to force one.
A style name Pygments does not know stops the build with a message that lists
the valid names.

`line_numbers: true` numbers all blocks. To number one block, write its fence
as `{ .python linenums="1" }` instead of the bare language name. Changing the
style, the theme or the setting rebuilds the affected pages in incremental
builds, and turning highlighting off removes the old stylesheet.

## Parallel builds

Large sites build faster when pages are converted and rendered by several
workers at once:

```yaml
build:
  workers: auto        # a number, or auto (one per CPU); 1 = serial (default)
  parallel_mode: auto  # auto, process or thread
```

`wg build -j 4` (or `--workers auto`) overrides `build.workers` for one
build. The output is byte for byte the same as a serial build: Markdown
conversion and template rendering run in the workers, while files are written
and plugin hooks run in the main process in page order. With
`parallel_mode: auto` the build forks worker processes where the platform
supports it (Linux, macOS) and uses threads otherwise, or when the build runs
inside a server such as `wg serve` or the studio. A parallel build runs every
`before_page_rendered` hook before the first page is rendered, then the
`after_page_rendered` hooks in page order; a plugin that needs one page's
before and after hooks to run back to back should keep `workers: 1`.
