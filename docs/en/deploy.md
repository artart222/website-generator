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
