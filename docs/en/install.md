# Install and CLI

[فارسی](../fa/install.md)

## Requirements

- Python 3.12 or newer (3.12, 3.13 and 3.14 are tested on Linux and Windows).
- Git, only to clone the repository and for `wg deploy` to Pages.
- No Node.js, npm or CDN is needed to build a site.

## Install from the repository

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python scripts/install_editable.py
```

This installs the seven packages (`wg-contracts`, `wg-themes`, `wg-core`,
`wg-runtime`, `wg-commerce`, `wg-studio` and the `website-generator` CLI) in editable mode. If PyPI is
slow or blocked, point pip at a mirror first (see [Running in Iran](iran.md)).

Outside the repository the default install is the static generator only;
the shop (`wg-commerce`), the order runtime (`wg-runtime`) and Studio (`wg-studio`) are extras.
Optional extras:

```bash
pip install website-generator                 # generator + CLI only (blog, docs, portfolio)
pip install "website-generator[commerce]"     # + shop pages, prices, cart and checkout
pip install "website-generator[runtime]"      # + the order runtime (Django service)
pip install "website-generator[studio]"       # + the self-hosted web panel
pip install "website-generator[all]"          # everything
pip install "wg-core[watch]"     # file-system events for live reload
pip install "wg-runtime[postgres,server]"   # PostgreSQL driver and gunicorn
```

## Commands

```bash
wg init my-site --starter blog   # blog, docs, portfolio; store, store-ir-payments need [commerce]
wg build                         # build into output/
wg serve --watch                 # preview with live reload
wg new page "About"
wg new post "Hello World"
wg theme create my-theme
wg deploy --list                 # publish targets from config.yaml
wg runtime django                # the commerce runtime on :8787
wg studio                        # the web panel on :8790/studio/
```

Every command takes `--config path/to/config.yaml`. `wg --help` and
`wg <command> --help` list all options.

## Check the installation

```bash
wg --help
python -m pytest
```
