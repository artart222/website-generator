# syntax=docker/dockerfile:1
#
# Images for `docker compose up` (see compose.yaml and docs/en/docker.md):
#   web      nginx serving the built static site and proxying the runtime
#   runtime  the Django commerce runtime (gunicorn), also used for Celery;
#            it serves the studio at /studio/ with compose.studio.yaml
#
# Nothing is downloaded at build or run time except pinned Python wheels
# (from PyPI, a mirror via PIP_INDEX_URL, or docker/wheelhouse/ offline).
# There is no npm, no CDN and no GitHub access.

ARG PYTHON_IMAGE=docker.io/library/python:3.13-slim-bookworm
ARG NGINX_IMAGE=docker.io/library/nginx:1.28-alpine

# ---------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH=/opt/wg/bin:$PATH

# ---------------------------------------------------------------------------
FROM base AS python-deps
# A PyPI mirror reachable from your network, e.g. a local devpi/nexus.
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=
WORKDIR /src
COPY docker/requirements.txt docker/requirements.txt
COPY docker/wheelhouse/ docker/wheelhouse/
RUN set -eu; \
    python -m venv /opt/wg; \
    if ls docker/wheelhouse/*.whl >/dev/null 2>&1; then \
      echo "Installing from docker/wheelhouse (offline)"; \
      set -- --no-index --find-links docker/wheelhouse; \
    else \
      set -- --index-url "$PIP_INDEX_URL"; \
      if [ -n "$PIP_TRUSTED_HOST" ]; then set -- "$@" --trusted-host "$PIP_TRUSTED_HOST"; fi; \
    fi; \
    /opt/wg/bin/pip install --only-binary=:all: --no-deps "$@" -r docker/requirements.txt
COPY packages/ packages/
COPY pyproject.toml README.md cli.py main.py dev.py ./
# The project's own packages build from source with the pinned setuptools
# already in the venv: no build isolation, no index.
RUN /opt/wg/bin/pip install --no-deps --no-index --no-build-isolation \
      ./packages/wg-contracts ./packages/wg-themes ./packages/wg-core ./packages/wg-commerce \
      ./packages/wg-runtime ./packages/wg-studio . \
 && /opt/wg/bin/pip check

# ---------------------------------------------------------------------------
FROM base AS site
# Config of the site to build, relative to the build context.
ARG WG_SITE_CONFIG=config.yaml
COPY --from=python-deps /opt/wg /opt/wg
WORKDIR /srv/site
COPY . /srv/site
RUN wg build --config "$WG_SITE_CONFIG" \
 && python docker/stage_site.py --config "$WG_SITE_CONFIG" --dest /srv/www

# ---------------------------------------------------------------------------
FROM ${NGINX_IMAGE} AS web
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    NGINX_ENVSUBST_FILTER=^NGINX_
COPY docker/nginx/default.conf.template /etc/nginx/templates/default.conf.template
# The site lives in html/current so the studio can publish a new version by
# swapping that folder (compose.studio.yaml shares it with the runtime).
COPY --from=site /srv/www /usr/share/nginx/html/current
EXPOSE 80 8787

# ---------------------------------------------------------------------------
FROM base AS runtime
ARG WG_SITE_CONFIG=config.yaml
RUN groupadd --system --gid 10001 wg \
 && useradd --system --uid 10001 --gid wg --home-dir /var/lib/wg --shell /usr/sbin/nologin wg \
 && mkdir -p /var/lib/wg/static /var/lib/wg/media /var/lib/wg/data /var/lib/wg/www /var/lib/wg-secrets \
 && chown -R wg:wg /var/lib/wg /var/lib/wg-secrets \
 && chmod 0755 /var/lib/wg-secrets
COPY --from=python-deps /opt/wg /opt/wg
# The runtime reads the integrations (payments, tax, ...) from the site config.
COPY --from=site --chown=wg:wg /srv/site /srv/site
# The published site, for the studio's "this server" target (compose.studio.yaml).
COPY --from=site --chown=wg:wg /srv/www /var/lib/wg/www/current
ENV DJANGO_SETTINGS_MODULE=wg_runtime.settings \
    WG_CONFIG_PATH=/srv/site/${WG_SITE_CONFIG} \
    WG_SECRETS_DIR=/var/lib/wg-secrets \
    RUNTIME_STATIC_ROOT=/var/lib/wg/static \
    RUNTIME_MEDIA_ROOT=/var/lib/wg/media
WORKDIR /var/lib/wg
USER wg
EXPOSE 8000
ENTRYPOINT ["python", "-m", "wg_runtime.container"]
CMD ["serve"]
