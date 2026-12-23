# Checking your site

[فارسی](../fa/checking.md) · [All languages](../index.md)

`wg check` reads the HTML your build wrote and tells you about links and
images that would be broken for a visitor, before they are. It uses only the
Python standard library, needs no server and no network, and exits with a
non-zero status when it finds a problem, so it works the same on your laptop
and in CI.

## Run it

```bash
wg check
```

By default it builds the site first (like `wg build`) and then scans the
output folder. To scan an output folder you built earlier, add `--no-build`:

```bash
wg build
wg check --no-build
```

## A sample report

This is the report for a small site that was broken on purpose: a link to a
page that does not exist, two anchors with no matching `id`, an image that is
not in the output, and an image with no `alt` attribute.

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

Problems are grouped by severity and then by kind. Each line gives the file in
the output folder, the line and column of the tag, and the tag itself; the
second line says what is wrong. The last line is a summary.

## What it checks

**Errors** (the command exits with 1):

- **Broken internal link**: an `href` or `src` on a page, stylesheet, script,
  `<iframe>`, audio, video or `srcset` that points to a page or file that is
  not in the output. A link to a folder needs an `index.html` in it.
- **Broken anchor**: a `#id` (or `<a name>`) that no element on the target page
  has. `#top` is always accepted.
- **Missing image**: an `<img>`, a `<picture>` source or a video `poster`
  whose file is not in the output, or an empty `src`.
- **Outside `site.base_path`**: a root-relative URL such as `/about/` on a site
  published under `/repo/` that does not start with the base path. It would
  work on your laptop and break on GitHub Pages.
- **llms files**: only when `llms.enabled` is true, `llms.txt` (and
  `llms-full.txt` when `llms.full_output` is also true) must be in the
  output, hold some text, be valid UTF-8 and start with a `# ` heading with
  the site name. Reported as *Missing llms file*, *Empty llms file* or
  *Malformed llms file*. With the option off nothing is checked.
- **Published products**: every published product (not `draft: true`,
  `published: false` or `status: draft`/`unpublished`/`archived`) must define at
  least one image (`image` or `images`), a non-empty `sku` (or first variant SKU),
  and a valid positive numeric price (Rial by default). Reported as
  *Published product missing image*, *Published product missing SKU* or
  *Published product missing or invalid Rial price* so incomplete products stay
  out of `sitemap.xml` and `llms.txt`.

**Warnings** (the exit code stays 0 unless you pass `--strict`):

- **Image without alt attribute**: an `<img>` with no `alt`. An empty
  `alt=""` is accepted because it says the image is decorative on purpose
  (`role="presentation"` and `role="none"` are accepted too).
- **External link did not answer**: only with `--external`, see below.

URLs on your own `site.base_url` are checked like internal links. `mailto:`,
`tel:`, `javascript:` and `data:` links and links to other sites are not
followed. File names are matched exactly, so `/Blog/` is reported even though
it works on a case-insensitive disk such as macOS or Windows and would fail on
a Linux server. What it does not look at: `url()` inside CSS files, links made
by JavaScript and `<meta>` tags.

## Options and exit codes

| Option | Effect |
| --- | --- |
| `--config PATH` | Config file (default `config.yaml`). |
| `--no-build` | Check the existing output folder without building. |
| `--strict` | Warnings fail the command too. |
| `--json` | Print the report as JSON instead of text. |
| `--external` | Also request external `http(s)` links; one that does not answer is a warning. |
| `--timeout SECONDS` | Wait for each external link (default 10). |
| `--force` | Allow `build.output_directory` outside the project, as for `wg build`. |

| Exit code | Meaning |
| --- | --- |
| 0 | No errors (and, with `--strict`, no warnings). |
| 1 | At least one error, or a warning with `--strict`. |
| 2 | Nothing to check: the output folder or its HTML pages are missing. |

Build messages go to stderr, so `wg check --json > report.json` writes only
the report. This is the start of it (with the list of problems cut to one
entry):

```json
{
  "ok": false,
  "summary": {
    "pages": 4,
    "links": 51,
    "external": 0,
    "errors": 4,
    "warnings": 1
  },
  "problems": [
    {
      "severity": "error",
      "rule": "broken-anchor",
      "file": "blog/first-post/index.html",
      "line": 73,
      "column": 12,
      "element": "<a href=\"/about/#results\">",
      "target": "/about/#results",
      "message": "no element with id \"results\" on /about"
    }
  ]
}
```

`ok` is true when the exit code would be 0 with the options you gave.

External links are never requested unless you ask. With `--external`, each
distinct `http(s)` address is requested (a `HEAD`, then a `GET` if that fails)
with the timeout above. A link that does not answer is only a warning, because
another site's outage should not stop you from publishing your own.

## Use it in CI and before a deploy

Run it between the build and the upload so that a broken link never goes live.
Warnings should block too if you want alt text to stay a habit, so use
`--strict`:

```yaml
- name: Build
  run: wg build --config config.yaml
- name: Check links and images
  run: wg check --no-build --strict --config config.yaml
```

The artart.dev site does exactly this in
`.github/workflows/deploy-artart.yml`, before the step that copies the files to
the server. See [Deploy](deploy.md) for the deploy targets.
