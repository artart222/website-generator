# Configuration

[فارسی](../fa/configuration.md)

## The config file

`config.yaml` (with `version: 2`) describes the site, its collections, the
theme, the build and the extensions. Paths are relative to the config file.

```yaml
version: 2
site:
  name: Bazaar Atelier
  language: fa
  base_url: https://example.com
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route: {prefix: blog}
theme:
  name: minimal-blog
build:
  output_directory: ./output
  template_engine: django
```

## Sites under a sub-path (`base_path`)

A GitHub Pages project site lives at `https://you.github.io/repo/`. Set
`site.base_url` to that address (or `site.base_path: /repo`) and every link,
asset, feed and sitemap entry gets the `/repo` prefix. `wg serve` serves the
site under the same prefix so you can check it locally.

## Extensions and plugins

Extensions and plugins are enabled in one ordered list:

```yaml
extensions:
  enabled:
    - wg-commerce
    - wg-seo
    - wg-sitemap
    - TaxonomyPlugin
    - FeedPlugin
```

Built-in plugins are named by class, your own by `module:Class`. The old
top-level `plugins:` key still works but prints a deprecation warning.

## Template engines

`build.template_engine` is `django` (the default) or `jinja` (install
`wg-core[jinja]`). A theme declares the engine it was written for in its
`theme.yaml`; a mismatch stops the build with a clear error.

## Parallel builds

Large sites build faster when pages are converted and rendered by several
workers at once:

```yaml
build:
  workers: auto        # a number, or auto (one per CPU); 1 = serial (default)
  parallel_mode: auto  # auto, process or thread
```

`wg build -j 4` (or `--workers auto`) overrides `build.workers` for one
build. The output is byte for byte the same as a serial build: Markdown
conversion and template rendering run in the workers, while files are written
and plugin hooks run in the main process in page order. With
`parallel_mode: auto` the build forks worker processes where the platform
supports it (Linux, macOS) and uses threads otherwise, or when the build runs
inside a server such as `wg serve` or the studio. A parallel build runs every
`before_page_rendered` hook before the first page is rendered, then the
`after_page_rendered` hooks in page order; a plugin that needs one page's
before and after hooks to run back to back should keep `workers: 1`.
