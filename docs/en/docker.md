# Docker Compose

[فارسی](../fa/docker.md)

`docker compose up` builds two images and starts the whole stack:

| Service    | What it is                                                     | URL                              |
|------------|----------------------------------------------------------------|----------------------------------|
| `web`      | nginx serving the built static site                            | http://localhost:8000            |
| `web`      | the same nginx, proxying the runtime (checkout API + admin)    | http://localhost:8787/admin/     |
| `runtime`  | the Django commerce runtime (gunicorn)                         | (behind nginx)                   |
| `postgres` | PostgreSQL 17, the default database                            | (internal only)                  |
| `init`     | one-shot job that creates missing secrets, then exits          |                                  |

The site in the build context (`config.yaml` by default) is built with
`wg build` while the image is built, so the static files are baked into the
`web` image. Rebuild after changing content: `docker compose up --build`.

## Quick start

```bash
docker compose up -d --build
docker compose exec runtime cat /var/lib/wg-secrets/admin_password
```

Open http://localhost:8000 for the site and http://localhost:8787/admin/
for the panel (user `admin`, the password printed above).

## Secrets

Nothing secret is written in `compose.yaml` or the images. On the first
start the `init` service writes random values to the `secrets` volume:
the Django secret key, the payment-callback secret, the Postgres password
and the first admin password. They are passed to the containers as
`*_FILE` paths and survive restarts. To use your own values, set the
variable itself (for example `DJANGO_SECRET_KEY`) in the runtime's
environment; a direct value wins over the file.

The SMTP password for order e-mails is not generated: write it once to
`smtp_password` in the same volume (it never goes into `.env` or the
repository):

```bash
docker compose run --rm -T --entrypoint sh init -c 'cat > /var/lib/wg-secrets/smtp_password' < smtp-password.txt
```

`docker compose down -v` deletes the volumes, including the database and
the secrets.

## Settings (`.env` next to `compose.yaml`)

| Variable | Default | Meaning |
|---|---|---|
| `WG_WEB_PORT` / `WG_RUNTIME_PORT` | `8000` / `8787` | Published ports |
| `WG_SITE_CONFIG` | `config.yaml` | Site config to build, relative to the repository |
| `WG_SITE_ORIGIN` | `http://localhost:8000` | Origin allowed to call the runtime (CORS) |
| `WG_RUNTIME_ORIGIN` | `http://localhost:8787` | Origin of the admin (CSRF) |
| `WG_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Host names the runtime answers |
| `WG_DATABASE_URL` | `postgres://wg@postgres:5432/wg` | Database; the password comes from the secrets volume |
| `WG_HTTPS` | `False` | `True` behind HTTPS: secure cookies and HTTPS redirect |
| `WG_BEHIND_TLS_PROXY` | `False` | `True` when a proxy in front terminates TLS |
| `WG_ALLOW_MOCK_PAYMENTS` | `False` | Allow the mock payment gateway |
| `WG_RUNTIME_LANGUAGE` | `fa` | Admin language (`fa` or `en`) |
| `WG_ADMIN_LOGIN_MAX_FAILURES` / `WG_ADMIN_LOGIN_IP_MAX_FAILURES` | `5` / `20` | Admin sign-in limit; see [Admin sign-in limit](commerce.md#admin-sign-in-limit) |
| `WG_ADMIN_LOGIN_WINDOW` / `WG_ADMIN_LOGIN_LOCKOUT` | `900` / `900` | Seconds counted over / seconds locked |
| `WG_EMAIL_NOTIFICATIONS` | `False` | Order e-mails; see [Order e-mails](commerce.md#order-e-mails) |
| `WG_EMAIL_SELLER` / `WG_EMAIL_FROM` | (empty) | Your address(es) and the sender |
| `WG_SMTP_HOST` / `WG_SMTP_PORT` / `WG_SMTP_USER` | (empty) / `587` | SMTP server; the password is the `smtp_password` secret (see Secrets) |
| `WG_SMTP_SSL` / `WG_SMTP_STARTTLS` | `False` / `True` | TLS from the start (port 465) or STARTTLS |
| `COMPOSE_PROFILES` | (empty) | `worker` also starts Redis + Celery |

### SQLite instead of Postgres

```bash
WG_DATABASE_URL=sqlite:////var/lib/wg/data/db.sqlite3
```

The database file lives in the `runtime-data` volume. The `postgres`
container still starts but is not used. The accounting export
(`accounting/accounting-export.jsonl`) is written to the same volume
(`WG_RUNTIME_DATA_DIR=/var/lib/wg/data`), never to the published site.

### Redis + Celery

```bash
COMPOSE_PROFILES=worker
WG_CELERY_EAGER=False
```

Without the profile, integration events run inside the web request
(`CELERY_TASK_ALWAYS_EAGER`), which is fine for a small shop.

## Building in Iran (no PyPI, no Docker Hub)

The images never download npm packages, fonts or anything from a CDN or
GitHub. The only downloads are the base images and the pinned Python
wheels in `docker/requirements.txt`. Both can come from a mirror or from
files you bring with you:

1. **Base images from a registry mirror.** Point the image variables at a
   mirror that is reachable from your server, for example:

   ```bash
   WG_PYTHON_IMAGE=<mirror>/library/python:3.13-slim-bookworm
   WG_NGINX_IMAGE=<mirror>/library/nginx:1.28-alpine
   WG_POSTGRES_IMAGE=<mirror>/library/postgres:17-alpine
   WG_REDIS_IMAGE=<mirror>/library/redis:7.4-alpine
   ```

   Or configure `registry-mirrors` in Docker's `daemon.json`, or
   `docker save` the images elsewhere and `docker load` them on the server.

2. **Python wheels from a local PyPI mirror.**

   ```bash
   PIP_INDEX_URL=https://pypi.mirror.example/simple
   PIP_TRUSTED_HOST=pypi.mirror.example   # only for a plain-HTTP mirror
   ```

3. **Fully offline.** On any machine with access to PyPI:

   ```bash
   python scripts/download_wheelhouse.py              # linux/amd64 server
   python scripts/download_wheelhouse.py --arch arm64 # linux/arm64 server
   ```

   Copy the repository (with `docker/wheelhouse/*.whl`) to the server.
   When the wheelhouse has wheels the build installs with
   `pip --no-index` and does not touch the network for Python packages.

## Checkout with a static host (GitHub or Cloudflare Pages)

A site published to Pages has no server of its own, so the runtime (checkout,
order status, admin) must run on a separate origin, usually a VPS inside
Iran. Run this stack on the VPS, then:

- set the runtime's `public_base_url` in `config.yaml` to the VPS address
  (for example `https://shop-api.example.ir`) and rebuild the site;
- set `WG_SITE_ORIGIN` to the Pages origin (for example
  `https://you.github.io`) so the browser may call the runtime;
- set `WG_RUNTIME_ORIGIN`, `WG_ALLOWED_HOSTS`, `WG_HTTPS=True` for the VPS.

## Studio in Compose

Add `compose.studio.yaml` to run the studio inside the stack (the runtime
serves it at `http://localhost:8787/studio/`):

```bash
docker compose -f compose.yaml -f compose.studio.yaml up -d
docker compose exec runtime cat /var/lib/wg-secrets/studio_owner_password
```

The owner (`WG_STUDIO_OWNER`, default `owner`) is created on the first
start with a generated password in the secrets volume. The site source and
the published site move to the `site-source` and `site-www` volumes, so
studio edits and publishes survive restarts; nginx serves
`/usr/share/nginx/html/current`, which the studio's **this_server** target
replaces in one step. The volumes are filled from the image only when they
are created: after that a rebuilt image does not replace the studio's files
(remove the volumes to start again from the repository). Without the
override file the stack behaves as before and the studio is off.
