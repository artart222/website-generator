# Deploy

[فارسی](../fa/deploy.md)

## Targets

`wg deploy [target]` builds the site and publishes it. Targets live in
`config.yaml`; secrets never do.

```yaml
deploy:
  default: pages
  targets:
    vps:
      adapter: same_server
      root: /var/www/example.com
      reload_command: [sudo, systemctl, reload, nginx]
    pages:
      adapter: github_pages
    cloudflare:
      adapter: cloudflare_pages
      project: my-site
      mode: wrangler
```

`wg deploy --list` shows them, `--dry-run` prints the commands without
running them and `--json` prints the result for scripts.

## Your own server

`same_server` copies the output into the web root through a staging folder,
swaps it in and runs `reload_command`, so visitors never see a half-copied
site. `keep_previous: true` keeps the old version as `<root>.previous`.

## GitHub Pages

`github_pages` pushes the output to the `gh-pages` branch of the
repository's `origin` (or `repository:`), with `.nojekyll` and an optional
`cname`. For a project site set `site.base_url` to
`https://<you>.github.io/<repo>`; the deploy refuses to publish when
`base_path` does not match. For HTTPS pushes name an environment variable
with `token_env: GITHUB_TOKEN`.

```bash
wg deploy pages --dry-run
wg deploy pages
```

## Cloudflare Pages

`mode: wrangler` runs `wrangler pages deploy` with `CLOUDFLARE_API_TOKEN`
(and `CLOUDFLARE_ACCOUNT_ID`) from the environment. Wrangler must already
be installed; it is never downloaded on the fly. `mode: git` pushes the
output to a repository connected to Cloudflare Pages instead.

```bash
export CLOUDFLARE_API_TOKEN=...   # from your shell, never from config.yaml
wg deploy cloudflare
```

## Checkout on a separate origin

Pages only serve static files. Run the runtime on a VPS (see
[Docker Compose](docker.md)), set the runtime's `public_base_url` in
`config.yaml` to the VPS address and allow the Pages origin with
`WG_SITE_ORIGIN`.

## Several sites on one server

One runtime (and the studio it serves) can run several sites. List them in a
YAML file and point `WG_SITES_FILE` at it:

```yaml
sites:
  - key: tea                       # lower-case letters, digits, dashes; stored on every row
    name: Tea House
    config: /srv/sites/tea/config.yaml
    hosts: [tea.example, www.tea.example]
  - key: books
    config: /srv/sites/books/config.yaml
    path: /books                   # chosen by path prefix instead of host
  - key: main
    config: /srv/sites/main/config.yaml
    default: true                  # requests that match nothing else
```

Each request goes to one site: by host first, then the longest matching path
prefix, then the `default` site; a request that matches none gets 404. For a
path site the prefix is part of every address the runtime and the studio make
(`/books/studio/`, `/books/checkout/session`). Add every host to
`DJANGO_ALLOWED_HOSTS`. Path sites on one host share its cookies, so give sites
with different staff their own hosts.

Per site: products, variants, stock, orders, payments, coupons, the outbox,
the audit log, studio builds and the studio activity log (a product slug, SKU
or coupon code only has to be unique within its site), the integrations and
payment settings (from that site's `config.yaml`), the studio's pages, theme,
trash and backups, and the accounting export (`orders.jsonl` becomes
`orders.<key>.jsonl`; the default goes under `sites/<key>/` in
`WG_RUNTIME_DATA_DIR`). Studio publishing to this server writes to
`WG_STUDIO_PUBLISH_DIR/<key>`. Studio users and roles are shared by all sites,
and so is the studio database: set `WG_STUDIO_DATA_DIR` to a folder outside
the sites. Without `WG_SITES_FILE` nothing changes.

Moving an existing single-site database: its rows have no site yet and are
not shown in any site. Back up the database, run the migrations
(`runtime.0008`, `wg_studio.0004`), then:

```bash
python wg_runtime/manage.py assign_site_data tea          # shows what would move
python wg_runtime/manage.py assign_site_data tea --apply  # moves it, in one transaction
python wg_runtime/manage.py check --database default      # warns while rows have no site
```
