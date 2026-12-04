# Extension Author Guide

[فارسی](EXTENSION_AUTHOR_GUIDE.fa.md)

This guide explains how to build and register an extension for the website generator.

## Extension package layout

A local extension package should live under `extensions/<name>/` and may include:

- `wg-extension.yaml` — extension manifest
- `extension.py` — Python entrypoint module
- `templates/` — extension-provided templates
- `assets/` — static assets copied into the build output
- `islands/*.js` — browser code included in the islands script (`wg-islands.js`)

## Manifest format

A minimal `wg-extension.yaml`:

```yaml
name: my-extension
version: 1
python:
  entrypoint: extensions.my_extension.extension:get_extension
```

If `python.entrypoint` is omitted, the generator will resolve a default entrypoint using the normalized package name.

## Python entrypoint

The entrypoint may expose either:

- a callable that returns an extension instance
- a class whose constructor returns the extension instance

Since 0.10 there is one base class, `wg_contracts.Extension` (also
available as `BaseExtension`; `BasePlugin` is a subclass of it). An
extension does any mix of two things:

- **Hooks**: a method named after a lifecycle event (`before_build`,
  `after_page_rendered`, `modify_template_context`, `inject_css`, ... see
  `wg_contracts.hooks.LifecycleEvent`) runs on that event. It gets only the
  keyword arguments it names, or all of them with `**kwargs`.
- **Registries**: the optional registration methods below.

The same class can be enabled as a package (entry point or
`wg-extension.yaml`) or directly as `"module:Class"` in
`extensions.enabled`.

```python
from wg_contracts import Extension


class Banner(Extension):
    def inject_css(self, page):
        return "/assets/banner.css"

    def after_build(self, site, **kwargs):
        print(f"{len(site.pages)} pages built")
```

The registration methods are:

- `register_models(registry)`
- `register_frontend_targets(registry)`
- `register_runtime_adapters(registry)`
- `register_build_hooks(registry)`
- `register_cli_commands(registry)`
- `register_plugins(registry)`
- `register_template_engines(registry)`
- `register_content_sources(registry)`

Example:

```python
from wg_contracts import BaseExtension

class MyExtension(BaseExtension):
    def register_build_hooks(self, registry):
        registry.register("after_build", self.on_after_build)

    def on_after_build(self, **kwargs):
        print("Extension after_build hook")


def get_extension():
    return MyExtension()
```

## Registration helper methods

Use the provided registries to extend core behavior.

- `registry.register(name, value, metadata=...)` for named definitions
- `registry.register_many(...)` when providing multiple model definitions or adapters
- `BuildHookRegistry.register(hook_name, func)` to run lifecycle hooks

## Content sources

A content source fills a collection from somewhere other than the site folder
(a headless CMS, a database, another repository). Register a factory under a
name; a collection uses it with `source: {type: <name>, ...}`:

```python
class NotesSource:
    def documents(self, settings):
        return [{"id": "1", "body": "# Hi", "metadata": {"title": "Hi"}}]


class MyExtension(BaseExtension):
    def register_content_sources(self, registry):
        registry.register("notes", NotesSource)
```

`documents(settings)` receives the collection's `source` mapping and returns
one dict per document: `id` (required, unique), `body`, `format` (`markdown`
or `html`) and `metadata` (front matter). The protocol is
`wg_contracts.ports.ContentSourcePort`; raise
`core.content_sources.ContentSourceError` for a readable build error.

## Template and asset discovery

The generator will include extension-provided `templates/` and `assets/` directories when the extension is loaded.

- `templates/` files are added to the active template search path
- `assets/` are copied into `output/assets/extensions/<slugified-extension-name>/`
- `templates/layouts/<name>.html` is a fallback layout: a page with
  `layout: <name>` uses the active theme's `layouts/<name>.html` when the theme
  has one, else the extension's (the `wg-commerce` product layout works this
  way), else the theme's `document` layout
- `islands/*.js` files are added, in name order, to the
  `static_islands_bundle` script. Each runs as
  `(function (wg) { ... })(window.wgIslands)`; `wg` offers `t(key, fallback)`
  (the `islands.*` messages), `formatNumber`, `formatMoney`, `resolveUrl`,
  `getRuntimeConfig`, `findRuntimeTarget`, `basePath`, `settings`,
  `register(component, mount)` for elements with
  `data-wg-island data-wg-component="<component>"`, and `onReady(fn)`

## Starters

A package can add `wg init --starter <name>` templates through the
`wg.starters` entry-point group. The entry point is a function returning
`{Path: text}` (use `core.starters.common_files(config_yaml)` for the
config and theme settings):

```toml
[project.entry-points."wg.starters"]
store = "wg_commerce.starters:store_files"
```

## Local path configuration

Local extensions can be located outside `extensions/` by setting `extensions.local_paths` in `config.yaml`.

Example:

```yaml
extensions:
  local_paths:
    - ./extensions
    - ./custom_extensions
  enabled:
    - my-extension
```

## Testing extensions

- Enable the extension in `config.yaml`
- Run `wg build`
- Confirm generated output includes template overrides, assets, or hook-driven content
