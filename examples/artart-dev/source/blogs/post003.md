---
title: Built-in link and alt-text checks in a Python static site generator
slug: built-in-link-checks
summary: Why I added wg check to Website Generator, what it looks for, and how it stops a broken link from reaching artart.dev.
authors:
  - Artin Mobasher
date: 2026-12-08
description: wg check scans the HTML a Python static site generator builds for broken links, broken anchors, missing images and images without alt text, and fails the deploy before a broken page goes live.
type: blog
layout: document
tags:
  - static-site-generators
  - accessibility
  - python
---

# Built-in link and alt-text checks in a Python static site generator

A few days ago I set up auto-deploy for this site. A push to `main` builds it and copies the files to the server, with no manual step. That is convenient, and it also means a typo in a link is live about a minute after I push it. Before that, a manual copy gave me a moment to look at the page. Now nothing does.

So I added a command to [Website Generator](https://github.com/artart222/website-generator) that looks at the result before it ships: `wg check`.

## What it checks

`wg check` builds the site, then reads the HTML files in the output folder. It uses only the Python standard library, so there is nothing extra to install, and it needs no server and no network.

Errors, which make the command exit with 1:

- a link to a page or file that is not in the output (pages, stylesheets, scripts, media);
- an anchor like `/about/#results` where the target page has no element with that `id`;
- an image whose file is missing;
- a root-relative link such as `/about/` that ignores `site.base_path`. That one works on my laptop and breaks on a site published under `/repo/`.

Warnings, which only fail the command with `--strict`:

- an `<img>` with no `alt` attribute. An empty `alt=""` is fine: it says the image is decorative on purpose.

File names are compared exactly. A link to `/Blog/` passes on a Mac or Windows disk and returns a 404 from a Linux server, so `wg check` reports it.

## What the report looks like

This is the output for a small test site that I broke on purpose:

```text
Errors (4)
  Broken internal link (1)
    blog/first-post/index.html:72:58  <a href="/guides/setup/">
      /guides/setup is not in the output
  Broken anchor (no element with that id) (2)
    blog/first-post/index.html:73:12  <a href="/about/#results">
      no element with id "results" on /about
    blog/first-post/index.html:73:58  <a href="#intro">
      no element with id "intro" on this page
  Missing image (1)
    blog/first-post/index.html:75:4  <img alt="Team photo" src="/assets/team.jpg" />
      /assets/team.jpg is not in the output

Warnings (1)
  Image without alt attribute (1)
    blog/first-post/index.html:77:4  <img src="/assets/logo.png">
      <img> has no alt attribute (use alt="" for a decorative image)

Checked 4 pages, 51 internal links: 4 errors, 1 warning (1 broken-link, 2 broken-anchor, 1 missing-image, 1 missing-alt)
```

Each problem has the file, the line and column, and the tag, so I can find it quickly. Problems are grouped by kind, and the last line is a summary. `--json` prints the same report for scripts, and the exit code is 0 (clean), 1 (problems) or 2 (nothing to check).

## How it runs in the deploy

The deploy workflow builds the site, then runs one extra step before anything is copied:

```yaml
- name: Check links and images (wg check)
  working-directory: examples/artart-dev
  run: wg check --no-build --strict --config config.yaml
```

`--no-build` reuses the build from the step before, and `--strict` turns the alt-text warning into a failure. If it fails, the workflow stops, and the files on the server stay as they were. I chose `--strict` on purpose: I would rather fix a missing `alt` than get into the habit of ignoring warnings.

On this site it reports nothing today. That is the result I want, but I would rather have a tool tell me so than rely on my own eyes.

## How this compares with other generators

Hugo does check one kind of link. If you write a link with `ref` or `relref` and the page does not exist, the build fails. A plain Markdown link like `[Install](/docs/install/)`, an image, or an anchor is not checked, and the Hugo docs now steer people towards a link render hook that does not raise an error. For the rest, people usually run an outside tool over the built folder, such as [lychee](https://github.com/lycheeverse/lychee) or [htmltest](https://github.com/wjdp/htmltest). Both are good, and either is a reasonable choice if you do not use Website Generator.

The difference here is small but real: the check ships with the generator, so it knows the output folder, the config and `site.base_path` without extra setup, and it is one line in the deploy. It is not a replacement for lychee on everything. It does not look inside CSS (`url()`), at links created by JavaScript, or at redirect rules. External links are only requested if you pass `--external`, and a dead one is a warning, never an error. A dedicated tool is better at that part, with caching, retries and rate limits.

## Try it

It is in the repository now and will be part of the next release. After an editable install, `wg check` in a site folder is all you need. There is a reference page with every option in the docs: [Checking your site](https://github.com/artart222/website-generator/blob/main/docs/en/checking.md).

If you find a kind of broken link it misses, tell me in an [issue](https://github.com/artart222/website-generator/issues). The checks are a few hundred lines of Python, and I would like them to be easy to extend.
