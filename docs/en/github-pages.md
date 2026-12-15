# Deploy to GitHub Pages

[فارسی](../fa/github-pages.md)

`wg build` writes the whole site as static files to
`build.output_directory` (`./output` by default). GitHub Pages can serve
that folder as it is. This page shows a GitHub Actions workflow that builds
and publishes it. To push the output to a `gh-pages` branch with
`wg deploy` instead, see [Deploy](deploy.md).

## Project sites and `site.base_path`

A user or organization site (`https://<you>.github.io/`) is served from the
root. A project site is served under the repository name, for example
`https://<you>.github.io/<repo>/`. For a project site set
`site.base_url` to that address, or set `site.base_path: /<repo>`; every
link, asset, feed and sitemap entry then gets the `/<repo>` prefix (see
[Configuration](configuration.md)).

```yaml
site:
  base_url: https://<you>.github.io/<repo>
```

## Turn on GitHub Pages

In the repository, open **Settings > Pages** and set **Source** to
**GitHub Actions**.

## GitHub Actions workflow

Save this as `.github/workflows/pages.yml`. It installs the generator from
PyPI, builds the site, checks it with `wg check`, and publishes the output
with the official `actions/upload-pages-artifact` and
`actions/deploy-pages` actions. If your site needs the shop or studio
packages at build time, install `website-generator[all]` instead.

```yaml
name: Deploy to GitHub Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: python -m pip install website-generator
      - run: wg build --config config.yaml
      - run: wg check --no-build --strict --config config.yaml
      - run: touch output/.nojekyll
      - uses: actions/upload-pages-artifact@v5
        with:
          path: output

  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v5
```

`.nojekyll` tells GitHub Pages not to process the files with Jekyll, which
would skip folders whose names start with an underscore. If your output
folder is not `output`, change `path:` and the `touch` line to match
`build.output_directory`.

## Search and JavaScript

Client-side search needs JavaScript. The build writes `search-index.json`
and a small script, and the search runs in the visitor's browser. The search
box is hidden until that script runs, so a visitor without JavaScript (or
with it turned off) sees no search box and nothing broken; every page is
still reachable through the navigation and links. There is no search that
works without JavaScript.
