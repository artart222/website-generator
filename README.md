# Website Generator

**Docs:** [English](docs/en/README.md) · [فارسی](docs/fa/README.md) · [all languages](docs/index.md)

[![Tests](https://github.com/artart222/website-generator/actions/workflows/tests.yml/badge.svg)](https://github.com/artart222/website-generator/actions/workflows/tests.yml)
[![Code Quality](https://github.com/artart222/website-generator/actions/workflows/pylint.yml/badge.svg)](https://github.com/artart222/website-generator/actions/workflows/pylint.yml)

Website Generator is a Markdown-first static site generator with an optional
shop and a Persian-first web panel. You write pages in Markdown, pick a theme,
and build HTML you can host anywhere — including on a server in Iran, with no
CDN and no Node.js.

It is for developers and shop owners who want a blog, documentation site,
portfolio or small store, with right-to-left Persian, Jalali dates and rial
prices built in, and a checkout that can run on a separate origin.

This repository's sample content and themes are the same pieces used to build
the demo site below.

**Live example:** [artart.dev](https://artart.dev), my portfolio and blog, is
built with Website Generator; its source is in
[examples/artart-dev](examples/artart-dev) (see [Examples](#examples)).

![Demo](Demo-Screenshot.png)

## What you get

- **Static sites** from Markdown, YAML and theme packages. Five themes ship in
  `wg-themes` (`minimal-blog`, `editorial-ledger`, `midnight-zine`,
  `sunlit-notes`, `docs-basic`); your own themes live in `themes/`, and local
  overrides in `site-theme/`.
- **Shop and checkout** (optional, `wg-commerce` and `wg-runtime`): product
  pages, a multi-item cart, stock reservation, **coupons**, card-to-card
  payments, order e-mails and a private accounting export. Card-to-card is the
  supported way to get paid; a real bank gateway is not bundled.
- **Studio**, a self-hosted, Persian-first, right-to-left panel: edit pages,
  products and coupons, build and publish, with **roles** (owner, editor,
  order manager), invites and an activity log.
- **Several sites** in one process (`WG_SITES_FILE`), selected by host or
  path, with a safe migration (`manage.py assign_site_data`).
- **Client-side search**, on by default, with no server and Persian-aware
  matching.
- **Parallel builds** (`build.workers` or `wg build -j`) with output
  identical to a serial build.
- **`wg check`** finds broken links, broken anchors, missing images and
  images without alt text in the built site, and fails CI when it should.
- **External content sources** (JSON or HTTP) so a collection can come from a
  CMS instead of files.
- **Django templates by default**; **Jinja2 is opt-in**
  (`build.template_engine: jinja`). Existing Django themes and templates keep
  working unchanged under the default.
- **Docker Compose** starts the site, the order runtime, Studio and Postgres
  with one command. Builds can use a PyPI mirror or an offline wheelhouse.

Python 3.12 or newer is required. The supported config format is
`config.yaml` with `version: 2`.

## Choosing it over Pelican

[Pelican](https://getpelican.com) is a mature Python static site generator
with a large plugin and theme ecosystem, and it is a great fit for many blogs.
Website Generator is also Python-only and Markdown-first, but aims at people
who want more built in from the first build:

- **Persian and right-to-left by default**: RTL layouts, Jalali dates, rial
  prices, Persian-aware client-side search and bilingual (English/Persian)
  docs, without extra plugins.
- **Five bundled themes** in `wg-themes`, switchable with one setting.
- **An optional store**: the Django-based `wg-commerce` and `wg-runtime`
  add products, cart, coupons and checkout when you need them, and stay out
  of the way when you don't.
- **Post-build auditing** with `wg check` for links, anchors, images and
  alt text, plus opt-in `llms.txt` and `llms-full.txt` output.

If you only need a classic blog and rely on Pelican's plugins, Pelican
remains a solid choice.

## Install

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python scripts/install_editable.py
```

This installs the seven packages (`wg-contracts`, `wg-themes`, `wg-core`,
`wg-runtime`, `wg-commerce`, `wg-studio` and the `website-generator` CLI) in
editable mode. From PyPI, `pip install website-generator` is the generator
and CLI only; add `[commerce]`, `[runtime]`, `[studio]` or `[all]` as needed.
See [Install and CLI](docs/en/install.md).

## Quick start: a blog or static site

```bash
wg init my-site --starter blog
cd my-site
wg build
wg serve --build-first
```

Open http://127.0.0.1:8000. For a Persian, right-to-left site with Jalali
dates, add `--language fa` to `wg init`. `wg new page "About"` adds a page;
`wg serve --watch` rebuilds on save and reloads the browser.

A timed walkthrough of these steps is in
[First site in 5 minutes](docs/en/five-minutes.md)
([فارسی](docs/fa/five-minutes.md)). Or, after install, build the sample site
in this repository with `wg build` and `wg serve --build-first`.

## Quick start: a shop

```bash
wg init my-shop --starter store
cd my-shop
wg build
wg serve --build-first
```

In another terminal, start the order runtime (checkout, order status and
admin):

```bash
wg runtime django
```

Open the site at http://127.0.0.1:8000 and the admin at
http://127.0.0.1:8787/admin/. The `store-ir-payments` starter is the same
shop with card-to-card already configured. Coupons, stock, payments and
order e-mails are in [Shop and runtime](docs/en/commerce.md)
([فارسی](docs/fa/commerce.md)).

## Quick start: Studio with Docker Compose

From this repository, with Docker installed:

```bash
docker compose up -d --build
docker compose exec runtime cat /var/lib/wg-secrets/studio_setup_code
```

Open http://localhost:8787/studio/setup/, enter the one-time setup code and
choose the owner's user name and password. The public site is at
http://localhost:8000 and the admin at http://localhost:8787/admin/. See
[Docker Compose](docs/en/docker.md) and [Studio](docs/en/studio.md)
([فارسی](docs/fa/docker.md), [استودیو](docs/fa/studio.md)).

Without Docker, after install:

```bash
wg studio create-owner owner
wg studio
```

Open http://127.0.0.1:8790/studio/.

## Examples

| Example | What it shows | Live | Source |
|---|---|---|---|
| **artart.dev** | A portfolio and blog: hero, project cards, a blog index and a post, the `minimal-blog` theme, search, sitemap and feeds | [artart.dev](https://artart.dev) | [examples/artart-dev](examples/artart-dev) ([فارسی](examples/artart-dev/README.fa.md)) |

![artart.dev rebuilt with the current Website Generator](examples/artart-dev/screenshot-home.png)

The source is the site's own Markdown, recovered from this repository's git
history and rebuilt with the current schema, so it builds like any project:

```bash
cd examples/artart-dev
wg build
wg serve --build-first
```

Open http://127.0.0.1:8000. The example's README says what came from the
history and what is new. The repository's own `config.yaml` and `source/`
(the Bazaar Atelier shop) are the second example; `wg init --starter` creates
the starters in [Quick start](#quick-start-a-blog-or-static-site).

## Documentation

The main guides exist in English and Persian, with the same chapters and
examples. Start at the [language index](docs/index.md).

### Guides in English and Persian

- [Documentation home](docs/en/README.md) · [خانهٔ مستندات](docs/fa/README.md)
- [Install and CLI](docs/en/install.md) · [نصب و خط فرمان](docs/fa/install.md)
- [First site in 5 minutes](docs/en/five-minutes.md) · [اولین سایت در ۵ دقیقه](docs/fa/five-minutes.md)
- [First site](docs/en/quickstart.md) (content, themes, live reload) · [اولین سایت](docs/fa/quickstart.md)
- [Configuration](docs/en/configuration.md) (search, sources, Jinja opt-in, parallel builds) · [پیکربندی](docs/fa/configuration.md)
- [SEO](docs/en/seo.md) · [سئو](docs/fa/seo.md)
- [Shop and runtime](docs/en/commerce.md) (cart, coupons, payments) · [فروشگاه و runtime](docs/fa/commerce.md)
- [Deploy](docs/en/deploy.md) (including several sites and `assign_site_data`) · [انتشار](docs/fa/deploy.md)
- [Checking your site](docs/en/checking.md) (`wg check`) · [بررسی سایت](docs/fa/checking.md)
- [Docker Compose](docs/en/docker.md) · [داکر کامپوز](docs/fa/docker.md)
- [Running in Iran](docs/en/iran.md) · [اجرا در ایران](docs/fa/iran.md)
- [Studio](docs/en/studio.md) (roles, invites, activity log) · [استودیو](docs/fa/studio.md)
- [Mix Persian and English](docs/en/rtl.md) · [ترکیب فارسی و انگلیسی](docs/fa/rtl.md)
- [Upgrading & deprecation policy](docs/en/upgrading.md) · [سیاست ارتقا و کنارگذاری](docs/fa/upgrading.md)
- [Deploy to GitHub Pages](docs/en/github-pages.md) · [انتشار روی GitHub Pages](docs/fa/github-pages.md)

### Reference (each English file has a Persian twin)

- User: [User Guide](docs/user/USER_GUIDE.md), [Migration Guide](docs/user/MIGRATION_GUIDE.md), [Troubleshooting](docs/user/troubleshooting.md)
  ([فارسی](docs/user/USER_GUIDE.fa.md), [مهاجرت](docs/user/MIGRATION_GUIDE.fa.md), [رفع مشکل](docs/user/troubleshooting.fa.md))
- Developer: [Developer Guide](docs/developer/DEVELOPER_GUIDE.md), [Theme Author Guide](docs/developer/THEME_AUTHOR_GUIDE.md), [Extension Author Guide](docs/developer/EXTENSION_AUTHOR_GUIDE.md), [Runtime Integration Guide](docs/developer/RUNTIME_INTEGRATION_GUIDE.md), [Release Checklist](docs/developer/RELEASE_CHECKLIST.md), [core modules](docs/developer/modules/core-project.md)
  ([فارسی](docs/developer/DEVELOPER_GUIDE.fa.md), [پوسته](docs/developer/THEME_AUTHOR_GUIDE.fa.md), [افزونه](docs/developer/EXTENSION_AUTHOR_GUIDE.fa.md), [runtime](docs/developer/RUNTIME_INTEGRATION_GUIDE.fa.md), [انتشار](docs/developer/RELEASE_CHECKLIST.fa.md), [ماژول‌ها](docs/developer/modules/core-project.fa.md))
- API: [API Reference](docs/api/index.md), [API classes](docs/api/classes.md)
  ([فارسی](docs/api/index.fa.md), [کلاس‌ها](docs/api/classes.fa.md))
- Examples: [artart.dev site](examples/artart-dev/README.md), [Creating Themes](docs/examples/creating-themes.md), [Writing Plugins](docs/examples/writing-plugins.md), [Launch Kit](docs/examples/LAUNCH_KIT.md)
  ([artart.dev](examples/artart-dev/README.fa.md), [فارسی](docs/examples/creating-themes.fa.md), [plugin](docs/examples/writing-plugins.fa.md), [کیت راه‌اندازی](docs/examples/LAUNCH_KIT.fa.md))
- Project: [CHANGELOG](CHANGELOG.md), [CONTRIBUTING](CONTRIBUTING.md), [ARCHITECTURE](ARCHITECTURE.md)
  ([تاریخچه](CHANGELOG.fa.md), [مشارکت](CONTRIBUTING.fa.md), [معماری](ARCHITECTURE.fa.md))

## Contributing and checks

See [CONTRIBUTING](CONTRIBUTING.md) ([فارسی](CONTRIBUTING.fa.md)) for setup
and pull-request conventions. After `python scripts/install_editable.py`,
the checks CI runs are:

```bash
python -m pytest --cov --cov-report=term-missing:skip-covered
ruff check .
mypy
pylint --rcfile=.pylintrc --fail-under=8.0 --fail-on=E,F $(git ls-files '*.py')
python scripts/audit_dependencies.py
python scripts/studio_messages.py --check
python scripts/compile_messages.py
```

`pytest` includes the English/Persian docs parity test
(`tests/test_docs_parity.py`). After a demo build you can also run
`python scripts/check_accessibility.py output/`. Do not run `ruff format`
on existing files; `ruff check` is enough.

-----------------------------------------------------------------------------------------

## Contributors

Thanks to the people outside the project whose work has been merged:

- [@friedman-max](https://github.com/friedman-max): reading time on posts ([#17](https://github.com/artart222/website-generator/pull/17)).
- [@suirindo](https://github.com/suirindo): the guide to mixing Persian and English text ([#23](https://github.com/artart222/website-generator/pull/23)).
- [@dheerajc8073](https://github.com/dheerajc8073): documentation of the Persian and Arabic search normalization rules ([#26](https://github.com/artart222/website-generator/pull/26)) and matching joined Persian search queries against ZWNJ and spaced forms ([#34](https://github.com/artart222/website-generator/pull/34)).
- [@sameershaik22](https://github.com/sameershaik22): machine-independent build benchmark ([#33](https://github.com/artart222/website-generator/pull/33)).
- [@maoji-y](https://github.com/maoji-y): build-time warning for Markdown images without alt text ([#15](https://github.com/artart222/website-generator/pull/15)).
- [@rithik2812](https://github.com/rithik2812): path guard for configured output and content-source paths ([#21](https://github.com/artart222/website-generator/pull/21)).
- [@blazze-dev](https://github.com/blazze-dev): tests for the edge cases of `wg backup --verify` ([#47](https://github.com/artart222/website-generator/pull/47)).
- [@Aditya-ha11](https://github.com/Aditya-ha11): test for `skipped_count` in `wg backup --json` output ([#51](https://github.com/artart222/website-generator/pull/51)).
- [@Tushar7777op](https://github.com/Tushar7777op): test that `wg backup --json` and the archive exclude files inside skipped directories ([#53](https://github.com/artart222/website-generator/pull/53)).

Want to help? See [CONTRIBUTING](CONTRIBUTING.md) ([فارسی](CONTRIBUTING.fa.md)).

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
| **USDT (BEP-20 / BSC)** | BNB Smart Chain (BEP-20) | `0x6EA724C78D52B1cA71966Bac7332F24FE3d62D39` |

### ⚠️ Important

- Make sure to select the correct network before sending.
- Only send USDT using the TRON (TRC20) network to the TRON (TRC20) USDT address above.
- Only send USDT (BEP-20 / BSC) on BNB Smart Chain (BEP-20) to the USDT (BEP-20 / BSC) address above. Do not send it on Ethereum Mainnet, even though that address matches the ETH address.
- Double-check the receiving address before confirming a transaction.
- Cryptocurrency transactions are irreversible.

### ❤️ Thank You!

Every contribution, star, issue, pull request, and word of encouragement means a lot.

Thank you for being part of my open-source journey!

-----------------------------------------------------------------------------------------

## License

MIT. See `LICENSE`. Bundled assets that keep their own license are listed in
`THIRD_PARTY_NOTICES.md`.
