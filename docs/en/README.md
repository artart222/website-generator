# Website Generator documentation

[فارسی](../fa/README.md) · [All languages](../index.md)

Website Generator turns Markdown, YAML and theme packages into a static
site, with an optional Django runtime for a shop (checkout, order status
and an admin panel). It works offline, needs no CDN and has Persian
(right-to-left, Jalali dates, rial prices) and English built in.

## Chapters

1. [Install and CLI](install.md): install the packages and the `wg` commands.
2. [First site in 5 minutes](five-minutes.md): install, create a blog, build it and open a preview.
3. [First site](quickstart.md): write content, pick a theme and use live reload.
4. [Configuration](configuration.md): `config.yaml`, `base_path`, extensions, Django templates (the default) or opt-in Jinja2, client-side search, external content sources and parallel builds.
5. [SEO](seo.md): meta tags, Open Graph, JSON-LD and `robots.txt`.
6. [Shop and runtime](commerce.md): products, cart and stock, coupons, payments and the admin panel.
7. [Deploy](deploy.md): `wg deploy` to your server, GitHub Pages or Cloudflare Pages, `wg check` for broken links before you publish, and several sites in one process (`WG_SITES_FILE`, `assign_site_data`).
8. [Checking your site](checking.md): `wg check` for broken links, anchors, missing images and alt text, its options, exit codes and use in CI.
9. [Docker Compose](docker.md): the whole stack with one command, including Studio, and offline builds.
10. [Running in Iran](iran.md): what works without PyPI, CDNs or GitHub.
11. [Studio](studio.md): the Persian-first web panel for editing, building and publishing, with roles, invites and an activity log.
12. [Mix Persian and English](rtl.md): keep links, code and numbers readable when directions mix.
13. [Upgrading & deprecation policy](upgrading.md): versions before 1.0, warnings for deprecated settings and how the changelog marks breaking changes.
14. [Deploy to GitHub Pages](github-pages.md): `wg build` output, `site.base_path` for project sites, a GitHub Actions workflow and how search works without JavaScript.
15. [Theme gallery](themes.md): the five bundled themes, how they look, when to pick each one, and how to switch and customize them.

A complete example site, the portfolio and blog
[artart.dev](https://artart.dev), is in
[examples/artart-dev](../../examples/artart-dev/README.md); it builds with
`wg build` like any project.

## Keeping the two languages in step

Every chapter exists in `docs/en/` and `docs/fa/` with the same file name
and the same sections. A test (`tests/test_docs_parity.py`) fails when one
side gets a chapter, a section or a code example the other lacks.
To help, read [CONTRIBUTING](../../CONTRIBUTING.md).
