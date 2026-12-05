# artart.dev (example site)

[فارسی](README.fa.md)

The portfolio and blog of Artin Mobasher, [artart.dev](https://artart.dev),
rebuilt with today's Website Generator as a self-contained example: a home
page with hero, project cards and a call-to-action block, a blog index, two
blog posts, the bundled `minimal-blog` theme, client-side search, a sitemap
and feeds.

![The rebuilt home page](screenshot-home.png)

## Build it

From the repository root, after `python scripts/install_editable.py`:

```bash
cd examples/artart-dev
wg build
wg serve --build-first
```

Open http://127.0.0.1:8000 for the home page,
http://127.0.0.1:8000/blog/project-design/ for the first post and
http://127.0.0.1:8000/blog/building-website-generator/ for the second.
The site is written to `output/`, which git ignores.

## Where the content comes from

The pages are the site's own source, recovered from this repository's git
history (commit `b6f0d27`, 22 March 2026, the last one with the portfolio
content and its committed `output/`): `source/index.md`,
`source/blogs/post001.md` and `source/assets/project-screenshot.png`, with
the text unchanged. Only the project files are new: `config.yaml` uses the
current `version: 2` schema, Django templates (the default) and the
`minimal-blog` theme from `wg-themes`; `wg-seo` and the feed plugin, which
did not exist then, are turned on, and `site.base_url` is `https://artart.dev`.
The original theme tweaks (`site-theme/`) were empty, so nothing is ported.

## Code highlighting

`config.yaml` sets `markdown.highlight` explicitly (`style: default`,
`dark_style: one-dark`). `minimal-blog` is a dark theme by its tokens, so
readers see `one-dark`; `default` is the fallback if the palette in
`theme.settings.yaml` is made light. The build writes the colours to
`assets/wg/highlight/highlight.css` and the theme links them, so the site
needs no code stylesheet of its own. The first post has no code block. The second post, Building Website
Generator, includes a highlighted Python example so you can see the colours
on a dark theme.
