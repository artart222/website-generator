# First site

[فارسی](../fa/quickstart.md)

A shorter, timed walkthrough from a clone to a preview is in
[First site in 5 minutes](five-minutes.md).

## Create a project

```bash
wg init my-site
cd my-site
```

The starter contains `config.yaml`, `theme.settings.yaml`, a home page in
`source/index.md`, a first post in `source/blogs/` and an empty
`site-theme/` folder for your own overrides.

## Build and preview

```bash
wg build
wg serve --watch
```

Open http://127.0.0.1:8000. Every save rebuilds only the changed pages and
reloads the open browser tabs. `--full` rebuilds everything, `--poll`
forces polling when file-system events are not available.

Before you publish, check the built site for broken links and missing images:

```bash
wg check
```

It exits with a non-zero status when it finds an error, so it also works in CI
(see [Deploy](deploy.md#check-before-you-publish)).

## Write content

Pages are Markdown with YAML front matter:

```markdown
---
title: About us
description: Who we are and how we work.
---

# About us

We make handmade tea trays in Isfahan.
```

`wg new page "About"` and `wg new post "Hello World"` create the file with
the front matter filled in. Persian titles get Latin slugs automatically.

Posts in a document layout show an estimate based on 200 words per minute, rounded up,
for both English and Persian. Set a positive integer such as `reading_time: 8`
in the front matter to override the estimate. Custom templates can use
`page_reading_time` (minutes, or empty for a non-post or a post without body text).

## Change the look

Pick a theme in `config.yaml` (`theme.name`): `minimal-blog`,
`editorial-ledger`, `midnight-zine`, `sunlit-notes` or `docs-basic`. Colours
and fonts live in `theme.settings.yaml`. These themes come with the
`wg-themes` package, so the project needs no `themes/` folder; a theme you
put in `themes/<name>/` wins over the bundled one. To change one template,
copy it into `site-theme/` with `wg theme eject partials/header.html` and
edit the copy. For what each theme looks like and when to
pick it, see the [theme gallery](themes.md).
