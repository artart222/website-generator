# First site in 5 minutes

[فارسی](../fa/five-minutes.md)

This walkthrough installs the CLI, creates a blog, builds it and opens a
preview. You need Python 3.12 or newer. No Node.js, npm or CDN is required.

## Install

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python scripts/install_editable.py
```

That installs the seven packages, including the bundled themes, the optional
shop, the order runtime and Studio. If PyPI is slow or blocked, see
[Running in Iran](iran.md). Other install options are in [Install and CLI](install.md).

## Create a blog

```bash
wg init my-site --starter blog
cd my-site
```

This writes `config.yaml` (version 2), a home page in `source/index.md`, a
first post in `source/blogs/hello-world.md` and an empty `site-theme/`
folder for your own template overrides. For a Persian, right-to-left site
with Jalali dates, add `--language fa` to the `wg init` line.

## Build and preview

```bash
wg build
wg serve --build-first
```

The site is written to `output/`. Open http://127.0.0.1:8000. Search is on
by default (`search-index.json`). Use `wg serve --watch` instead of
`--build-first` to rebuild on save and reload the browser.

## Add a page

```bash
wg new page "About"
wg build
```

The new page is `source/about.md`, with the title already filled in. After
the rebuild it is at http://127.0.0.1:8000/about/. `wg new post "Hello"`
adds a blog post the same way. Persian titles get a Latin slug automatically.

## What to do next

- Change the look: set `theme.name` in `config.yaml` (`minimal-blog`,
  `editorial-ledger`, `midnight-zine`, `sunlit-notes` or `docs-basic`) and
  colours in `theme.settings.yaml`. See [First site](quickstart.md).
- A shop: `wg init my-shop --starter store`, then
  [Shop and runtime](commerce.md) (cart, coupons, card-to-card).
- A panel in the browser: [Studio](studio.md), or
  [Docker Compose](docker.md) for the site, the runtime and Studio in one
  command.
- Search, parallel builds (`wg build -j auto`), external content sources
  and the optional Jinja2 engine (`build.template_engine: jinja`; Django
  templates stay the default) are in [Configuration](configuration.md).
- Several sites on one server, and moving existing data with
  `assign_site_data`, are in [Deploy](deploy.md#several-sites-on-one-server).
