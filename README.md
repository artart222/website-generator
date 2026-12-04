# Website Generator

**Docs:** [English](docs/en/README.md) · [فارسی](docs/fa/README.md) · [all languages](docs/index.md)

[![Tests](https://github.com/artart222/website-generator/actions/workflows/tests.yml/badge.svg)](https://github.com/artart222/website-generator/actions/workflows/tests.yml)
[![Code Quality](https://github.com/artart222/website-generator/actions/workflows/pylint.yml/badge.svg)](https://github.com/artart222/website-generator/actions/workflows/pylint.yml)

Markdown-first static site generator for developers who want themes, collections, plugins, and room to customize.

It turns Markdown content, YAML configuration, theme packages, and optional frontend tooling into a deployable static site in `output/`. The project is designed around collections, themes, and plugins so you can grow from a simple blog to a more customized portfolio, docs site, or content-heavy project without rewriting the core.

This version officially supports `config.yaml` with `version: 2` and the `django` template engine. Legacy `version: 1` config is still accepted during migration, but it is deprecated and will emit warnings.

This repository also dogfoods the engine: the sample content and themes in the repo are the same pieces used to generate the demo site output.

![Demo](Demo-Screenshot.png)

## Why It Stands Out

- Five themes ship in the `wg-themes` package (installed with the CLI), your own themes live in `themes/`, and project overrides live in `site-theme/`, so you can customize without forking everything.
- Collections give you clean routing for blogs, pages, docs, or product catalogs instead of one flat content folder.
- Plugins let you add behavior such as collection indexes, sitemaps, or metadata extraction without editing the build core.
- Optional JSON export and a React section make it possible to build hybrid static sites without abandoning the generator.
- The codebase is small enough to read, learn from, and extend if you want a generator that feels like your own tool instead of a black box.

## Fastest Demo

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python scripts/install_editable.py
wg build
wg serve --build-first
```

Then open `http://127.0.0.1:8000`.

## What It Does

- Builds static HTML from Markdown files with front matter
- Organizes content through named collections such as `blog`, `pages`, or `shop`
- Renders pages with theme layouts, partials, and block templates
- Lets you override theme files locally through `site-theme/`
- Supports plugins for tasks like collection indexes, special pages, keywords, and sitemaps
- Can optionally export page data as JSON, build Tailwind CSS, and ship one collection as a static React app

## Documentation

### Guides in English and Persian

The main guides exist in both languages with the same chapters: install
and CLI, first site, configuration, SEO, shop and runtime, deploy, Docker
Compose and running in Iran.

- English: [docs/en/README.md](docs/en/README.md)
- فارسی: [docs/fa/README.md](docs/fa/README.md)
- Language index: [docs/index.md](docs/index.md)

The reference material below is in English:

### User Documentation
- [User Guide](docs/user/USER_GUIDE.md) — End-user workflows, CLI commands, content authoring
- [Migration Guide](docs/user/MIGRATION_GUIDE.md) — Config v1 to v2 upgrade guidance
- [Troubleshooting](docs/user/troubleshooting.md) — Common issues and solutions

### Developer Documentation
- [Developer Guide](docs/developer/DEVELOPER_GUIDE.md) — Core architecture and build lifecycle
- [Theme Author Guide](docs/developer/THEME_AUTHOR_GUIDE.md) — Theme package conventions
- [Extension Author Guide](docs/developer/EXTENSION_AUTHOR_GUIDE.md) — Extension development
- [Runtime Integration Guide](docs/developer/RUNTIME_INTEGRATION_GUIDE.md) — Runtime setup
- [Release Checklist](docs/developer/RELEASE_CHECKLIST.md) — Release readiness

### API Reference
- [API Reference](docs/api/index.md) — Complete class and method documentation

### Examples & Tutorials
- [Creating Themes](docs/examples/creating-themes.md) — Custom theme development
- [Writing Plugins](docs/examples/writing-plugins.md) — Plugin development
- [Launch Kit](docs/examples/LAUNCH_KIT.md) — Quick-start scaffolding

### Module Documentation
Detailed developer docs for each module:
- [Core Modules](docs/developer/modules/) — Project, Site, Config, etc.
- [Engines](docs/developer/modules/engines-base-engine.md) — Template engines
- [Plugins](docs/developer/modules/core-plugin-manager.md) — Plugin system
- [Extensions](docs/developer/modules/core-extension-manager.md) — Extension system

## Quick Start

### 1. Install

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
```

Activate the virtual environment:

#### ***Windows:***

```powershell
.\.venv\Scripts\Activate.ps1
```

#### ***Linux/mac:***

```bash
source .venv/bin/activate
```

Install all workspace packages (monorepo):

```bash
python scripts/install_editable.py
```

This installs `wg-contracts`, `wg-themes`, `wg-core`, `wg-runtime`, `wg-commerce`, `wg-studio`, and the root `website-generator` CLI in editable mode. CI uses the same package order.

### 2. Build the included sample site

```bash
wg build
```

The generated site will be written to `output/`.

### 3. Preview locally

```bash
wg serve --build-first
```

Open `http://127.0.0.1:8000`.

### 4. Live reload while editing

```bash
wg serve --watch
```

Every save rebuilds the changed pages (incremental; `--full` rebuilds
everything) and reloads open browser tabs. With the optional `watchdog`
package (`pip install "wg-core[watch]"`) changes arrive as file-system
events; without it the watcher polls (`--interval`, or force it with
`--poll`). `wg watch` rebuilds without serving. A failed rebuild is logged
and watching continues.

If you prefer not to install the CLI entry point, the same commands can be run with `python cli.py ...`.

## Commerce Is Optional

`wg-core` has no shop code. Prices, product pages, carts, checkout and the
order runtime come from the `wg-commerce` extension (enable `wg-commerce` in
`extensions.enabled`). A blog, docs or portfolio site builds without it.
See [docs/en/commerce.md](docs/en/commerce.md#commerce-is-optional).

- Product price, currency and stock template keys (`page_price`,
  `page_currency`, `page_availability_label`, ...) are added by the
  `wg-commerce` plugin, not by `wg-core`.
- Prices and the "Buy now" link on listing cards come from the same plugin
  through the `collection_card` hook.
- `runtime_catalog` collections get their product pages from the
  `wg-commerce` plugin through the `load_collection_entries` hook; core only
  fetches the catalog snapshot.
- `pip install website-generator` installs the generator and CLI only.
  Add the shop with `pip install "website-generator[commerce]"` and the
  order runtime with `"website-generator[runtime]"` (`[all]` for both).
  `wg runtime ...` and the store starters tell you which extra is missing.
- The `product` layout and the cart, checkout and order-status islands ship
  in `wg-commerce` (`templates/layouts/product.html`, `islands/commerce.js`).
  Any theme can show product pages; a theme's own `layouts/product.html`
  overrides the default.
- Multi-item cart: **Add to cart** collects products in the browser and the
  cart block checks them out in one order. The runtime prices every line
  itself and reserves the stock in the same transaction
  (`select_for_update`); cancelling releases it, sending uses it, and
  unpaid orders are never cancelled automatically. See
  [Cart and stock](docs/en/commerce.md#cart-and-stock).
- Money and dates: rial by default with Persian digits and Jalali dates on
  Persian sites, in the static pages, the cart and order status islands,
  the studio and the order e-mails; Toman only with
  `site.currency_display: toman`. See
  [Prices and dates](docs/en/commerce.md#prices-and-dates).
- The accounting export is private: it is written to
  `runtime-data/accounting/` (or `WG_RUNTIME_DATA_DIR`), never into the
  build output, and an `output_file` inside the output is refused. See
  [Accounting export](docs/en/commerce.md#accounting-export).
- Order e-mails (off by default): placed, paid and sent, to the shopper
  (optional e-mail field in the cart) and to you, in Persian or English
  with rial amounts and Jalali dates. SMTP comes from the environment only;
  sent through Celery, or right away when no worker runs. See
  [Order e-mails](docs/en/commerce.md#order-e-mails).
- Payments: the demo site and the store starters use card-to-card. The order status page
  shows the amount and your card details, the shopper enters nothing, and
  only the seller marks the order paid (studio or admin). The bundled
  Shaparak-like gateway is a development mock, refused when `DEBUG` is
  off. A real gateway is one class implementing `PaymentProviderAdapter`
  in its own package, listed in `WG_RUNTIME_ADAPTER_PROVIDERS`; no core
  change. See [Payments](docs/en/commerce.md#payments).
- The `store` and `store-ir-payments` starters come from `wg-commerce`
  (`wg.starters` entry points); `blog`, `docs` and `portfolio` have no shop,
  runtime or payment settings.

## Studio (Web Panel)

`wg-studio` is an optional, self-hosted web panel for people who do not use
a terminal: Persian by default (English switch), one owner account, and it
works without the shop. See [docs/en/studio.md](docs/en/studio.md).

```bash
pip install "website-generator[studio]"
wg studio create-owner owner   # password from the prompt or WG_STUDIO_OWNER_PASSWORD(_FILE)
wg studio                      # http://127.0.0.1:8790/studio/
```

With the order runtime installed, the runtime serves the studio at
`/studio/` (set `WG_STUDIO_ENABLED=False` to turn it off).

- **Sign-in limit**: failed sign-ins are limited per account and per IP
  address (5 and 20 in 15 minutes by default, then a 15-minute lockout),
  audited, configurable with `WG_STUDIO_LOGIN_*`; see
  [docs/en/studio.md](docs/en/studio.md#sign-in-limit).
- **Backup**: one zip with the site tree (no output, `.git`, `.env`, ...)
  and a `dumpdata` of the database; restore steps in
  [docs/en/studio.md](docs/en/studio.md#backup-and-restore).

- **Pages and posts**: create (same file as `wg new`), edit front matter and
  Markdown, preview in a sandboxed frame; saving never overwrites a file
  changed on disk since it was opened. Deleting asks first and moves the
  file to a recoverable trash.
- **Site and theme**: site name, language/direction, rial/Toman display,
  theme, preset and design tokens (`theme.settings.yaml`), and copying theme
  files into `site-theme/` (or moving them to the trash); YAML saves keep
  comments and formatting, and a backup is kept first.
- **Build**: one button runs the normal build pipeline in a separate
  process (`python -m wg_studio.worker build`), with a live log and a
  succeeded/failed result; one run at a time.
- **Publish**: the `wg deploy` adapters (same server, GitHub Pages,
  Cloudflare Pages, Git) from `deploy.targets`, secrets from the
  environment only; `WG_STUDIO_PUBLISH_DIR` adds a `this_server` target
  (on in a plain `docker compose up`; the owner picks a password on the
  first-run setup page).
- **Products** (with the runtime): products, variants and stock; every stock
  change is recorded like in the admin, reserved stock can be corrected but
  not below open orders without an explicit confirmation, prices show in
  rial (Toman opt-in). Deleting a product or variant
  that an order uses archives it instead (unpublished, orders keep it).
- **Card-to-card**: the card number, account holder, bank and note the
  customer sees after ordering (saved in `config.yaml`, used by the
  runtime for the next order without a restart).
- **Orders**: list and inspect orders; "Payment received" (card-to-card),
  "Mark as sent" and "Cancel this unpaid order" go through the runtime's
  state machine as POST actions. There is no way to set a status directly,
  and orders are never deleted (cancel or refund them instead).

## Runtime Support

This generator now includes an official Django runtime companion for commerce and order workflows.

- `runtime.targets[].type: django_service` is the supported runtime target.
- `fastapi_service` is still recognized as a deprecated alias for compatibility.
- Use `wg runtime django` to launch the local Django runtime server.

### Runtime-backed catalog builds

You can keep editorial content (`pages`, `blog`, `docs`) file-based while ingesting products from runtime at build time.

```yaml
content:
  collections:
    shop:
      type: runtime_catalog
      model: product
      route:
        prefix: shop
      layout: product

runtime:
  targets:
    - name: commerce-api
      type: django_service
      public_base_url: http://localhost:8787
  catalog_snapshot:
    enabled: true
    target: commerce-api
    url_path: /catalog/snapshot
    output_dir: ./output/data/runtime
```

When enabled, the build fetches published products from runtime, writes `catalog.json`, and generates static catalog/product pages from that snapshot. `wg-core` only fetches the snapshot (through its `CatalogSourcePort`); turning products into pages is done by the `wg-commerce` extension, so a `runtime_catalog` collection needs `wg-commerce` in `extensions.enabled`.

### Runtime admin quickstart

The first back-office implementation is Django admin.

```bash
python wg_runtime/manage.py migrate
python wg_runtime/manage.py createsuperuser
python wg_runtime/manage.py bootstrap_runtime_roles
python wg_runtime/manage.py runserver 127.0.0.1:8787
```

Then open `http://127.0.0.1:8787/admin/`.

Role bootstrap command:

```bash
python wg_runtime/manage.py bootstrap_runtime_roles --assign-user <username> --assign-role merchandiser
```

Default roles:

- `admin`
- `editor`
- `merchandiser`
- `support`

Operational policy in this phase:

- orders, payments, and refunds are inspection-only in admin
- product, variant, inventory, and media are operationally editable
- stock edits create inventory-adjustment records and audit events
- media can be managed via URL metadata or optional file upload (`MEDIA_ROOT` / `MEDIA_URL`)

## Start a New Site

Scaffold a fresh project:

```bash
wg init my-site
cd my-site
wg build
wg serve --build-first
```

The scaffold creates:

- `config.yaml`
- `theme.settings.yaml`
- `source/index.md`
- `source/blogs/hello-world.md`
- `site-theme/`

`--starter blog|docs|portfolio` are static sites with no shop, runtime or
payment settings. The shop starters (`--starter store` and
`store-ir-payments`) are provided by `wg-commerce`
(`pip install "website-generator[commerce]"`); without it `wg init` says so
and creates nothing.

## CLI Commands

### Build and preview

```bash
wg build
wg serve --build-first
wg serve --watch        # rebuild on save + live reload
wg watch                # rebuild on save, no server
```

### Create content

```bash
wg new page "About"
wg new post "Hello World"
wg new post "Release Notes" --slug release-notes
```

### Theme tools

```bash
wg theme create my-theme
wg theme inspect
wg theme eject partials/header.html
```

- `theme create` scaffolds a new theme under `themes/<name>/`
- `theme inspect` prints the active theme manifest as JSON
- `theme eject` copies one file from the active theme into `site-theme/` so you can override it locally

### Studio

```bash
wg studio [--site .] [--host 127.0.0.1] [--port 8790]
wg studio create-owner owner
wg studio check
```

## Project Layout

```text
website-generator/
|-- cli.py
|-- config.yaml
|-- theme.settings.yaml
|-- source/
|   |-- index.md
|   `-- blogs/
|-- themes/            # your own themes (bundled ones: packages/wg-themes)
|-- site-theme/
|-- styles/
|-- output/
|-- docs/
`-- tests/
```

## Content Model

Content files are typically Markdown with YAML front matter.

Example:

```md
---
title: Hello World
summary: My first post.
date: 2026-03-22
type: blog
layout: document
tags:
  - python
  - static-site-generator
blocks:
  - type: hero
    content:
      title: Welcome
      text: Block-based sections can be rendered before the page body.
---

# Hello World

This is the Markdown body.
```

Collections in `config.yaml` decide where files live and how they route:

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
```

That setup generates post URLs under `/blog/<slug>/` and can also create a collection index page at `/blog/`.

## Configuration

The current config format is the nested v1 schema:

```yaml
version: 1

site:
  name: My Site
  description: Portfolio and blog
  base_url: https://example.com
  author: Your Name
  navigation:
    - title: Home
      type: index
    - title: Blog
      collection_index: blog

content:
  source_directory: ./source
  data_dir: ./source/data
  collections: {}

theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme

build:
  output_directory: ./output
  asset_dirs:
    - ./source/assets
  template_engine: django

extensions:
  enabled:            # extension packages and plugins, in load order
    - CollectionIndexerPlugin
    - SpecialPagesPlugin
    - SitemapPlugin

experimental:
  export_data:
    enabled: false
  react:
    enabled: false
  tailwind:
    enabled: false
```

Legacy flat config keys are still normalized internally, but new projects should use the v1 structure above.

## SEO

Enable the `wg-seo` extension (on in the demo and every starter):

```yaml
extensions:
  enabled: [wg-seo, ...]
seo:                                   # all optional
  title_template: "{title} | {site}"
  default_image: /assets/share.png
  twitter: {site: "@handle"}
  alternates: {en: "https://en.example.com"}   # hreflang for a parallel site
  robots: {disallow: ["/drafts/"]}             # or file: ./robots.txt
```

Every page gets a `<title>`, meta description (front matter `description`,
then `summary`, then the first words of the body), a canonical URL that
includes `site.base_path`, Open Graph and Twitter card tags, `og:locale`
and hreflang alternates (`translations: {en: /en/about/}` in front matter),
and JSON-LD: `WebSite` on the home page, `BlogPosting` for posts, `Product`
with an `Offer` when `wg-commerce` is on, and a `BreadcrumbList`.
Front matter `seo: {title, description, image, canonical, type}` overrides
any of them and `noindex: true` adds `robots` noindex (and leaves the page
out of the sitemap). The build also writes `robots.txt` pointing at the
sitemap. Themes print it all with `{{ seo_head|safe }}`.

## Docker Compose

`docker compose up -d --build` starts the static site (http://localhost:8000)
and the commerce runtime with its admin panel
(http://localhost:8787/admin/) on PostgreSQL. Secrets are generated on the
first start; nothing is downloaded from npm or a CDN, and the build can use
a PyPI mirror or an offline wheelhouse. See
[docs/en/docker.md](docs/en/docker.md) (فارسی: [docs/fa/docker.md](docs/fa/docker.md)).

## Deploy

`wg deploy [target]` builds the site and publishes it to a target from
`config.yaml` (`--dry-run` prints the commands, `--list` shows the targets,
`--json` prints the result):

```yaml
deploy:
  default: pages
  targets:
    vps:                       # copy into the nginx root on this server
      adapter: same_server
      root: /var/www/example.com
      reload_command: [sudo, systemctl, reload, nginx]
    pages:                     # GitHub Pages (gh-pages branch)
      adapter: github_pages    # repository defaults to this checkout's origin
    cloudflare:                # Cloudflare Pages
      adapter: cloudflare_pages
      project: my-site
      mode: wrangler           # CLOUDFLARE_API_TOKEN from the environment
      # mode: git + repository: push to a Pages-connected repository
```

For a GitHub Pages project site set `site.base_url:
https://<you>.github.io/<repo>` so pages are built under `/<repo>/`; the
deploy checks it. Secrets are never read from `config.yaml`: tokens come
from environment variables (`token_env: GITHUB_TOKEN` names one for HTTPS
pushes) and are redacted from logs and results. The same API is available
to Python code (`from core.deploy import deploy`).

## Themes and Overrides

The bundled themes (`minimal-blog`, `editorial-ledger`, `midnight-zine`,
`sunlit-notes`, `docs-basic`) ship as package data in `wg-themes`
(`packages/wg-themes/wg_themes/themes/`), so a pip-installed `wg build`
finds them without a `themes/` folder. A theme in your project's
`themes/<theme-name>/` wins over an installed one with the same name, and
other packages can add themes through the `wg.themes` entry-point group.

Themes declare:

- layouts such as `base`, `document`, `collection`, and `not_found`
- assets like theme CSS and static directories
- design tokens such as colors, typography, spacing, and radius
- supported block templates
- preset variants for reusable component styles

The active theme is selected in `config.yaml`:

```yaml
theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
```

Theme settings are project-local and let you change presets or tokens without editing the theme package itself:

```yaml
preset: default
presets: {}
stylesheets: []
scripts: []
```

For one-off template or CSS overrides, put files in `site-theme/`. Files there take priority over the packaged theme. `wg theme eject` is the quickest way to copy a theme file into that override area.

Built-in themes currently included in this repo:

- `minimal-blog`
- `docs-basic`
- `editorial-ledger`
- `midnight-zine`
- `sunlit-notes`

## Optional Frontend Features

Tailwind and React export both require Node.js on your machine.

### JSON export

Enable page JSON output for headless or hybrid frontends:

```yaml
experimental:
  export_data:
    enabled: true
    output_dir: ./output/data
    include_collections: []
```

This writes `site.json` plus one `page.json` per generated page.

### Tailwind

Enable Tailwind compilation during the build:

```yaml
experimental:
  tailwind:
    enabled: true
    input: ./styles/tailwind.input.css
    output: ./styles/tailwind.css
    config: ./tailwind.config.js
    minify: false
```

### React export

One collection can be exported through the bundled Next.js app in `react-app/`:

```yaml
experimental:
  export_data:
    enabled: true
  react:
    enabled: true
    collection: shop
    app_dir: ./react-app
    export_subdir: shop
    base_path: /shop
    asset_prefix: /shop
```

React export requires `experimental.export_data.enabled: true` because the Next.js app reads the generated JSON payloads. This is intended for hybrid sites where most pages are static templates, but one section benefits from a React frontend.

## Development

Run tests (with coverage, as CI does; the build fails below 80%):

```bash
pytest
python -m pytest --cov
```

Check that the built wheels install and work outside the checkout. CI does
this on Linux and Windows in two jobs: `package-core` installs the default
`website-generator` (no shop), checks that `import wg_commerce` fails and
builds the blog starter, then adds `website-generator[studio]` and checks
the panel still runs without the shop (`--profile studio`); `package-shop`
installs `website-generator[all]` and builds the store starter:

```bash
python -m pip wheel --no-deps --wheel-dir dist ./packages/wg-contracts ./packages/wg-themes ./packages/wg-core ./packages/wg-runtime ./packages/wg-commerce ./packages/wg-studio .
python -m venv /tmp/wg-try && /tmp/wg-try/bin/pip install --find-links dist website-generator==0.10.0
cd /tmp && /tmp/wg-try/bin/python <repo>/scripts/smoke_install.py --profile core
```

After uploading a release to TestPyPI by hand, the **TestPyPI trial
install** workflow (manual, `workflow_dispatch`) installs it into fresh
environments and runs the same smoke test. No workflow publishes anything
or uses secrets, and every workflow runs with a read-only token.

Audit third-party dependencies (pinned `requirements.txt` and the installed
environment, excluding this repo's editable packages):

```bash
python scripts/audit_dependencies.py
```

Useful references:

- [docs/en/README.md](docs/en/README.md) · [docs/fa/README.md](docs/fa/README.md)
- [docs/user/USER_GUIDE.md](docs/user/USER_GUIDE.md)
- [docs/developer/DEVELOPER_GUIDE.md](docs/developer/DEVELOPER_GUIDE.md)
- [docs/examples/LAUNCH_KIT.md](docs/examples/LAUNCH_KIT.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)

## Tech Stack

- Python 3.12+ (required by Django 6.1)
- Django templates
- Markdown
- PyYAML (ruamel.yaml in the studio, to keep comments when it edits YAML)
- Optional Tailwind CSS
- Optional Next.js static export

-----------------------------------------------------------------------------------------

## ☕ Support My Work

If you find my projects useful, consider supporting their development. Your support helps me dedicate more time to building, maintaining, and improving open-source software.

Donations are completely optional and greatly appreciated!

### 💜 Cryptocurrency Donations

You can support my work using any of the following cryptocurrencies:

| Cryptocurrency | Network | Address |
|---|---|---|
| **Bitcoin (BTC)** | Bitcoin | `bc1qvsxstkpxwwsvmfyu2qf5jtsycq8vzwmk5ppkph` |
| **Ethereum (ETH)** | Ethereum Mainnet | `0x6EA724C78D52B1cA71966Bac7332F24FE3d62D39` |
| **Tether (USDT)** | TRON (TRC20) | `TSf87iFL6tzMALAym24RGfTvt5n3Vd51zK` |

### ⚠️ Important

- Make sure to select the correct network before sending.
- Only send USDT using the TRON (TRC20) network to the USDT address above.
- Double-check the receiving address before confirming a transaction.
- Cryptocurrency transactions are irreversible.

### ❤️ Thank You!

Every contribution, star, issue, pull request, and word of encouragement means a lot.

Thank you for being part of my open-source journey!

-----------------------------------------------------------------------------------------

## License

MIT. See `LICENSE`.
