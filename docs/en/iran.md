# Running in Iran

[فارسی](../fa/iran.md)

## What the project never downloads

- Fonts: Vazirmatn is bundled; themes load nothing from Google Fonts.
- Scripts and styles: no CDN; everything is in the built `output/`.
- npm: not needed for the build or the Docker images.
- GitHub: the runtime never calls it; only `wg deploy` to Pages uses git.

A built site and a running runtime work on a network with no access to the
outside world.

## Python packages through a mirror

```bash
pip config set global.index-url https://pypi.mirror.example/simple
python scripts/install_editable.py
```

For machines with no access at all, download the wheels elsewhere with
`python scripts/download_wheelhouse.py` and build the Docker images
offline (see [Docker Compose](docker.md)).

## Docker images through a mirror

Set `WG_PYTHON_IMAGE`, `WG_NGINX_IMAGE`, `WG_POSTGRES_IMAGE` and
`WG_REDIS_IMAGE` to a registry mirror you can reach, configure
`registry-mirrors` in Docker, or move the images with `docker save` and
`docker load`.

## Static hosting and checkout

GitHub Pages and Cloudflare Pages can be slow or blocked for some visitors.
For an audience inside Iran prefer a server in Iran (`same_server` deploy
or Docker Compose). If the site is on Pages, run checkout and the admin on
a VPS in Iran and point `public_base_url` at it.

## Persian content

Set `site.language: fa` for right-to-left layout, Persian digits and Jalali
dates. Slugs stay Latin so URLs are easy to share. Prices are stored in rial.

For text inside one page that mixes directions — a Latin product name in a
Persian article, a URL, a code sample, a number — see
[Mixed-direction text](rtl.md).
