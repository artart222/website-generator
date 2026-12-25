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

## Check before you publish

`wg check` builds the site and scans the HTML it wrote, so a broken link never
goes live. Add `--no-build` to scan the existing output folder instead. The
full reference, with a sample report, is [Checking your site](checking.md).

```bash
wg check
wg check --no-build --strict
wg check --json > check-report.json
```

**Errors** (the command exits with 1):

- a broken internal link: an `href` or `src` that points to a page or file that
  is not in the output (pages, stylesheets, scripts, media, `srcset`);
- a broken anchor: `#id` that no element on the target page has;
- a missing image: an `<img>` (or a `<picture>` source or video poster) whose
  file is not in the output, or an empty `src`;
- a root-relative URL that does not start with `site.base_path`, which would
  break on a sub-path such as `https://user.github.io/repo/`.

**Warnings** (the exit code stays 0 unless you pass `--strict`):

- an `<img>` with no `alt` attribute. `alt=""` is accepted: it marks the image
  as decorative on purpose (so does `role="presentation"`).

Addresses on your own `site.base_url` are checked like internal links;
`mailto:`, `tel:` and other sites are not. File names are matched exactly, so a
link such as `/Blog/` that works on macOS or Windows but not on a Linux server
is reported. The report lists each problem by file, line and element, grouped by
kind, and ends with a summary. Exit codes: 0 clean, 1 problems, 2 nothing to
check (no output folder or no pages).

| Option | Effect |
| --- | --- |
| `--config PATH` | Config file (default `config.yaml`). |
| `--no-build` | Check the existing output folder without building. |
| `--strict` | Warnings fail the command too. |
| `--json` | Print the report as JSON (`ok`, `summary`, `problems`). |
| `--external` | Also request external `http(s)` links. A link that does not answer is a warning, never an error. |
| `--timeout SECONDS` | Wait per external link (default 10). |
| `--force` | Allow `build.output_directory` outside the project, as for `wg build`. |

To make it part of a GitHub Actions deploy, run it between the build and the
upload:

```yaml
- run: wg build --config config.yaml
- run: wg check --no-build --strict --config config.yaml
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

## Back up your site

`wg backup` packs your site configuration (`config.yaml`), content, data files,
`theme.settings.yaml`, site theme overrides and assets into a portable `.tar.gz`
archive so moving hosts takes one step. Secrets (`.env`, `.env.*`, keys, certificates
and credential files), VCS folders (`.git`), virtualenvs, caches, previous backups
and the build output folder are always excluded.

```bash
wg backup
wg backup --output ./backups/before-move.tar.gz
wg backup --output /tmp/site-backup.tar.gz --force
wg backup --verify
wg backup --verify ./backups/before-move.tar.gz
```

Writing the archive outside the project folder requires `--force`. Pass
`--verify` to check archive integrity, safe member paths (no `..`, absolute
paths, or symlinks), presence of `config.yaml`, and absence of secrets or
excluded files. Pass an archive path after `--verify` to check an existing
backup without creating a new one.

### Restore a backup on a new machine

Follow these steps to move a site to another host or recover it from an
archive. Run the commands from the folder that holds the archive unless a
step says otherwise.

1. Verify the archive before you extract it. The check confirms that the
   archive is intact, that every member has a safe relative path (no `..`,
   no absolute or drive-letter paths, no symbolic links, hard links or
   special files), that `config.yaml` or `config.yml` is present, and that
   no secrets or other excluded files slipped in. It exits with status 1
   when anything is wrong, so do not extract an archive that fails it.

   ```bash
   wg backup --verify ./backups/site.tar.gz
   ```

2. Extract it into a clean, empty directory, so files left over from an
   older copy cannot mix with the restored ones:

   ```bash
   mkdir -p ../restored-site
   tar -xzf ./backups/site.tar.gz -C ../restored-site
   cd ../restored-site
   ```

3. Put back the secrets that the backup left out on purpose: `.env` and
   `.env.*` files, private keys, certificates and credential files. Copy
   them from your password manager or secret store, never from the archive.
   Website Generator does not read `.env` files itself; settings that name
   an environment variable, such as `token_env` for deploys or
   `headers_env` for content sources, read the process environment. Export
   those variables on the new host, or recreate the `.env` file that your
   shell, CI or Docker Compose loads. The runtime reads its secrets, such as
   `DJANGO_SECRET_KEY`, from the environment variable or from the file named
   by `<NAME>_FILE`.

   ```bash
   export DJANGO_SECRET_KEY='replace-with-your-secret'
   export GITHUB_TOKEN='replace-with-your-token'
   ```

4. Check and build the restored site:

   ```bash
   wg check
   wg build
   ```

   `wg check` builds the site and reports broken links and other problems.
   Fix anything it reports before you publish.

### Check a backup from a script

Add `--json` to print a machine-readable result. For an existing archive the
JSON object has `archive`, `verified`, `file_count` and `issues`. The exit
status is still 0 when the archive is fine and 1 when it is not, so a deploy
script can stop on failure:

```bash
if ! wg backup --verify ./backups/site.tar.gz --json > backup-verify.json; then
  cat backup-verify.json >&2
  exit 1
fi
```

### Schedule regular backups

This cron entry makes a backup every night at 03:15 and verifies it. Older
archives in `backups/` are not included in new backups.

```cron
15 3 * * * cd /srv/site && .venv/bin/wg backup --output ./backups/daily.tar.gz && .venv/bin/wg backup --verify ./backups/daily.tar.gz
```
