# Website Generator documentation

[فارسی](../fa/README.md) · [All languages](../index.md)

Website Generator turns Markdown, YAML and theme packages into a static
site, with an optional Django runtime for a shop (checkout, order status
and an admin panel). It works offline, needs no CDN and has Persian
(right-to-left, Jalali dates, rial prices) and English built in.

## Chapters

1. [Install and CLI](install.md): install the packages and the `wg` commands.
2. [First site](quickstart.md): create, build and preview a site with live reload.
3. [Configuration](configuration.md): `config.yaml`, `base_path`, extensions and template engines.
4. [SEO](seo.md): meta tags, Open Graph, JSON-LD and `robots.txt`.
5. [Shop and runtime](commerce.md): products, cart and stock, payments and the admin panel.
6. [Deploy](deploy.md): `wg deploy` to your server, GitHub Pages or Cloudflare Pages.
7. [Docker Compose](docker.md): the whole stack with one command, offline builds.
8. [Running in Iran](iran.md): what works without PyPI, CDNs or GitHub.
9. [Studio](studio.md): the web panel for editing, building and publishing in a browser.

## Keeping the two languages in step

Every chapter exists in `docs/en/` and `docs/fa/` with the same file name
and the same sections. A test (`tests/test_docs_parity.py`) fails when one
side gets a chapter, a section or a code example the other lacks.
