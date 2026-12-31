# Changelog

[فارسی](CHANGELOG.fa.md)

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/) (pre-1.0: minor versions may break).

## [Unreleased]

### Added

- `tests/test_backup.py` now checks that neither the `files` list in `wg backup --json` output nor the backup archive contains a skipped path or a file inside a skipped directory, matching whole path components so similarly named folders are not confused. Only tests changed. Thanks to @Tushar7777op for this contribution (#53, closes #52).

- `tests/test_backup.py` now checks the `skipped_count` field in `wg backup --json` output: it counts the excluded sensitive and ignored paths, and none of those paths appears in the backup's `files` list. Only tests changed. Thanks to @Aditya-ha11 for this contribution (#51, closes #50).

- Optional `/.well-known/security.txt` output (RFC 9116) for security researchers, off by default (`security_txt.enabled`). When enabled, the build writes `output/.well-known/security.txt` with the required `Contact` and `Expires` fields and the optional `Encryption`, `Acknowledgments`, `Preferred-Languages`, `Canonical`, `Policy` and `Hiring` fields; `Canonical` defaults to `<site.base_url>/.well-known/security.txt`. Enabling it without a contact or an expiry, or with an invalid value, stops the build with a configuration error, and `wg check` reports a missing or malformed file as an error and an expiry in the past as a warning. Documented in the English and Persian SEO and checking guides.

- `tests/test_backup.py` now covers the edge cases of `wg backup --verify`: secrets in nested folders and in any letter case, an empty `.git` directory entry, Windows-style backslash traversal and drive-letter paths, hardlink and FIFO members, duplicate member names, and `config.yml` as an accepted site configuration. Only tests changed. Thanks to @blazze-dev for this contribution (#47, closes #46).

- A backup and restore cookbook in the English and Persian deploy guides (`docs/en/deploy.md` and `docs/fa/deploy.md`): verifying an archive with `wg backup --verify` before extracting it into a clean directory, putting back the secrets the backup leaves out (`.env` files, keys, certificates) through environment variables or `*_FILE` paths, checking and building the restored site with `wg check` and `wg build`, checking `wg backup --verify --json` from a script, and a cron example for nightly backups (#44).

- The faceted search filters can be styled per site. `search.css` reads optional custom properties (`--wg-search-filter-surface`, `--wg-search-filter-color`, `--wg-search-filter-border`, `--wg-search-filter-label-color`, `--wg-search-filter-focus`, `--wg-search-filter-radius`, `--wg-search-filter-gap` and `--wg-search-meta-color`) that fall back to the previous look, and drop-down options use the page's colour scheme so they stay readable on dark themes. The English and Persian theme guides show how to set them from `site-theme/styles/overrides.css` with logical properties for RTL and LTR pages (#45).

- `wg check` now validates the `llms` output when `llms.enabled` is true: `llms.txt`, and `llms-full.txt` when `llms.full_output` is also true, must exist in the output, be non-empty, be valid UTF-8 and start with a `# ` heading. Problems are errors (`missing-llms`, `empty-llms`, `malformed-llms`); nothing is checked when the option is off. Documented in the English and Persian checking guides.

- A bilingual "Theme gallery" chapter (`docs/en/themes.md` and `docs/fa/themes.md`) describing the five bundled themes, with a comparison table, when to pick each theme, how to enable it with `theme.name` and customize it in `theme.settings.yaml`. Linked from the docs indexes, the quickstart and the `wg-themes` README (#11).

- Optional `llms.txt` and `llms-full.txt` output for AI agents and coding assistants (`llms.enabled` and `llms.full_output`, both off by default). `llms.txt` lists the searchable pages grouped by collection, with absolute URLs and each page's summary or description; `llms-full.txt` adds the Markdown of the same pages without front matter, plus the readable text of front-matter `blocks` and the product details of product pages. Documented in the English and Persian user guides (#18).

- Mixed Persian and English (RTL/LTR) documentation guide (`docs/en/rtl.md` and `docs/fa/rtl.md`), covering page direction, inline `<span dir="ltr">` and `<code dir="ltr">` spans, fenced code blocks, and `<pre dir="ltr"><code>` when syntax highlighting is disabled. Thanks to @suirindo for this contribution (#23, closes #14).

- Two documentation chapters in English and Persian: "Upgrading & deprecation policy" (`docs/en/upgrading.md`), on versions before 1.0, warnings for deprecated settings and how the changelog marks breaking changes, and "Deploy to GitHub Pages" (`docs/en/github-pages.md`), on the `wg build` output, `site.base_path` for project sites, a GitHub Actions workflow with `actions/upload-pages-artifact` and `actions/deploy-pages`, and the fact that client-side search needs JavaScript.

- A "Search normalization" section under Search in `docs/en/configuration.md` and `docs/fa/configuration.md`, describing how search runs in the browser and the normalization rules shared by the Python index builder and the JavaScript search: NFKC and lowercasing, Arabic and Persian letter forms, diacritics and tatweel, the zero-width non-joiner and direction marks, and Persian and Arabic digits, with examples and the current joined-word limitation (#24). Thanks to @dheerajc8073 for this contribution (#26, closes #25).

- While converting Markdown, the build now warns about each raw HTML `<img>` tag that has no `alt` attribute, giving the source path, the line in the converted HTML and the image URL. The build still succeeds. The build and `wg check` share one rule in `core/accessibility.py`: a missing `alt` is reported, while `alt=""`, `role="presentation"` and `role="none"` mark the image as decorative and stay quiet. Documented in the English and Persian user guides. Thanks to @maoji-y for this contribution (#15, closes #13).

### Changed

- Dependencies: python-slugify is updated from 9.2.1 to 10.0.1 in `requirements.txt`, `docker/requirements.txt` and `packages/wg-core/pyproject.toml`. python-slugify 10 removed the legacy algorithm that 9.x used by default, which would change some existing URLs, for example Persian headings with the ezafe mark (`تاریخچهٔ تغییرات` went from `تاریخچه-تغییرات` to `تاریخچهٔ-تغییرات`) and titles with HTML entities such as `Tom&apos;s Diner`. To keep every existing URL, `make_slug()` and the extension asset folder names now use `core.slugify_legacy`, a small adaptation of the frozen legacy pipeline from python-slugify 9.2.1 (MIT, Copyright (c) Val Neekman @ Neekware Inc.), so generated slugs stay byte-identical to 9.2.1. `tests/test_slug_compat.py` checks this against a fixture of 9.2.1 outputs for the repository's headings, titles and file names plus Persian, HTML-entity, invisible-character, Hindi, Tamil, CJK, emoji and random inputs.

- The serial 1,000-post build benchmark no longer uses a fixed 20-second wall-clock limit. It builds equivalent 100-post and 1,000-post blog sites in the same run and fails if the larger build takes 25 times as long or more, so the result no longer depends on machine speed or coverage instrumentation while a quadratic slowdown is still caught. The 1,000-post correctness checks and the parallel-build test are unchanged. Thanks to @sameershaik22 for this contribution (#33, closes #20).

### Fixed

- Search now ignores soft hyphens (U+00AD) inside a word instead of leaving them in place, so a query such as `cooperate` finds text written as `co` + U+00AD + `operate`, and the Persian `میشود` finds the same word split by a soft hyphen. Unlike the zero-width non-joiner, a soft hyphen is removed rather than turned into a space, in both the Python normalization and `search.js`, and the search normalization section of the English and Persian configuration guides describes it.

- Search now finds Persian words typed without the zero-width non-joiner or the space between their parts: a joined query such as `میشود` or `کتابها` matches `می‌شود` / `می شود` and `کتاب‌ها` / `کتاب ها`, and the standalone word `به` is contracted to `ب` so `بموقع` matches `به موقع`, without changing words that end in `به` such as `تجربه`. The Python index builder and the JavaScript search use the same rules, checked by a parity test, and the search normalization section of the English and Persian configuration guides is updated. Thanks to @dheerajc8073 for this contribution (#34, closes #24).

- `wg serve` and `wg watch` no longer miss an edit saved while a rebuild triggered by a config change is running: the watcher is now recreated before the rebuild instead of after it, so a second quick edit to the site config also rebuilds. A `theme.settings.yaml` created after the dev server started is now watched too, so its tokens apply without a restart. New regression tests cover editing `site.name` and `theme.name` in the config and token overrides in `theme.settings.yaml` during a live session.

- The `theme.settings.yaml` written by `wg init` no longer overrides the chosen theme. It used to set its own colours and fonts under `tokens`, so every bundled theme was built with the same light palette instead of its own, and component entries such as `header: default` under `presets` that the theme does not define, which produced 4 to 6 "Ignoring incompatible theme preset override" warnings on every build. The starter file now contains only `preset: default`, an empty `presets` map, empty `stylesheets` and `scripts` lists, and commented-out `tokens` examples, so switching `theme.name` shows that theme's own palette and typography without warnings. This applies to all starters, including the shop starters.

### Security

- `content.collections.<name>.index.output_path` and the `source.path` of a JSON content source are now checked against the output folder and the project. Values with `..`, absolute paths (POSIX, Windows drive or UNC) and paths that resolve outside through a symlink are rejected with an error that names the setting, so a configured path can no longer make a build write or read outside those folders. An absolute `source.path` is rejected even when it points inside the project. The returned index path is built from the validated value, so surrounding spaces are dropped. Documented in the English and Persian user guides. Thanks to @rithik2812 for this contribution (#21, closes #19).

- Links and images in Markdown, raw HTML and front-matter blocks no longer keep a script-capable URL. Python-Markdown passed destinations through unchanged, so `[x](javascript:alert(1))` became a live `javascript:` link. The build now replaces `javascript:`, `vbscript:`, `data:text/html` and `data:application/xhtml+xml` URLs in `href`, `src`, `action`, `formaction`, `poster` and `<object data>` with `#`. Before checking the scheme it decodes character references and removes every character up to U+0020, because browsers ignore tabs, newlines and control characters inside a scheme (`java\tscript:`, a leading `\x01`), the trick behind Hugo's GHSA-cr4m-55q6-j7x8. `data:image/...` and all other URLs are unchanged.

### Removed

- The experimental React/Next.js app (`react-app/`) and its `spa_subtree` frontend target (`framework: next_static_export`). It was never shipped in the wheels, no CI job built it, and its Next.js 14 dependencies had known npm advisories; the built-in frontend islands (plain JavaScript, no Node.js) and the JSON export cover the same ground. It is archived on the [`archive/react-app`](https://github.com/artart222/website-generator/tree/archive/react-app) branch. Old configs keep loading: `experimental.react` is ignored with a warning, and a `frontend.targets` entry of type `spa_subtree` is skipped with a warning. Both warnings point to the replacement: enable the JSON export (`experimental.export_data`) and copy a frontend you built yourself with a `custom_framework_target` entry (see "Bring your own frontend" in the user guide). The disabled `experimental.react` block is gone from the starters and the sample `config.yaml`.

## [0.10.0] - 2026-12-04

Phase 5: parallel page rendering, client-side search, external content
sources, Jinja2 as an opt-in template engine (Django stays the default),
one extension registration API, coupons, studio roles and several sites
in one process.

### Added

- Reading time on posts: posts in the document layout of all five bundled themes show an estimated reading time next to the date, at 200 words per minute rounded up. Authors can set it by hand with a positive integer `reading_time` in the front matter. The label is translated (`2 min read`, «۲ دقیقه مطالعه», with Persian digits on a Persian site), and templates get the number as `page_reading_time`. Thanks to @friedman-max for this contribution (#17, closes #12).

- `wg check`: builds the site (or, with `--no-build`, reads the existing output folder) and scans the HTML for broken internal links (`href`/`src` of pages, styles, scripts and media, also `srcset`), broken `#anchors`, missing images and root-relative URLs that skip `site.base_path`; all of these are errors and the command exits with 1. An `<img>` without an `alt` attribute is a warning (`alt=""` is accepted as decorative); `--strict` fails on warnings too. The report groups problems by kind with file, line and element and ends with a summary; `--json` prints it for scripts, `--external` also requests external links (a failure there is only a warning). Addresses on `site.base_url` are checked as internal links, and file names are matched exactly so case mistakes that work on macOS or Windows show up before a Linux server serves them. Standard library only. The artart.dev deploy workflow runs it with `--strict` before uploading, so a broken link or a missing alt never goes live.

- Configurable code highlighting: `markdown.highlight` (`enabled`, `style`, `dark_style`, `line_numbers`, plus `appearance: light|dark|auto` to override the theme's own appearance) replaces hand-made code stylesheets. The build writes one Pygments stylesheet scoped to `.codehilite` to `assets/wg/highlight/highlight.css` and links it from every bundled theme (Django and Jinja); a custom `base.html` only has to loop over `stylesheets`. Each bundled theme declares a light and a dark default pair in `theme.yaml` (`highlight:`; `minimal-blog` `default`/`one-dark`, `midnight-zine` `friendly`/`dracula`, `editorial-ledger` `solarized-light`/`solarized-dark`, `sunlit-notes` `gruvbox-light`/`gruvbox-dark`, `docs-basic` `default`/`github-dark`) and the site's config overrides it. The light or dark style is picked from the resolved background colour, `appearance: auto` writes both under `prefers-color-scheme` and `[data-theme="dark"]`, `line_numbers: true` numbers every block (one block with `{ .python linenums="1" }`), an unknown style name stops the build with the list of valid names, and `enabled: false` emits no markup, stylesheet or link. Output is identical in parallel builds, incremental builds follow style and theme changes, and Studio builds use their own site's settings. The demo site's `styles/code.css` is gone and the artart.dev example sets its styles explicitly.

- Parallel builds: `build.workers` (a number or `auto`; default 1) and `wg build -j/--workers` convert Markdown and render pages with several workers; `build.parallel_mode` is `auto`, `process` or `thread` (`auto` forks processes where it can and the build is not inside a server, otherwise threads). Files are written and hooks run in the main process in page order, so the output is byte-identical to a serial build (tested in English and Persian, in both modes, and on the 1,000-post benchmark). A 1,000-post blog builds in about 1.3 s instead of 2.2 s on a laptop. In a parallel build all `before_page_rendered` hooks run before rendering starts.

- Client-side search, on by default (`search.enabled`, `search.text_chars`): the build writes `search-index.json` and `assets/wg/search/search.js`/`search.css`, and every bundled theme shows the island (`{{ search_box|safe }}` in the header). No dependencies, no server; addresses follow `base_path`. Matching folds Persian/Arabic letter forms, diacritics, ZWNJ and Persian/Arabic digits (the same rules in Python and JavaScript, checked against each other). The box is labelled, announces results in a live region, is hidden without JavaScript and is translated (fa/en `search.*` keys). Pages leave the index with `search: false` or `noindex: true`.

- External content sources: a collection with `source:` instead of `path:` is filled through a content source (`wg_contracts.ports.ContentSourcePort`). Core ships `json`, which reads a file or an HTTP(S) URL, finds the list (`items`), maps fields to front matter (`fields`, dotted paths, `extra_fields`), converts Markdown or inserts trusted HTML (`format`), sends tokens only from environment variables (`headers_env`) and fails the build with a clear message (or skips the collection with `on_error: warn`). The documents become ordinary pages (hooks, models, routes, search). Extensions add source types with `register_content_sources(registry)`.

- Jinja2 as an opt-in engine: Django templates stay the default and a default build never loads Jinja, so bundled and existing Django themes, overrides and blocks render exactly as before (tested, including Django-only tags such as `{% spaceless %}` and `{% with %}`). `build.template_engine: jinja` switches to Jinja2, which is now installed with `wg-core` (the `jinja` extra is empty). Under Jinja, Django-engine templates are rewritten as they load for the subset wg templates use (`{% t %}` and the other wg tags, `{% load %}`, `forloop`, `|default:` and other filters with arguments, `{% cycle %}`, `{% empty %}`, `block.super`, mapping keys before attributes, calling `d.items` in loops), so every bundled theme, in English and Persian, with the blog and store starters, gives byte-identical HTML with both engines (tested); a template outside that subset stops a Jinja build with an error naming the file and the way back to the default. Jinja themes (`engine: jinja`) still require the Jinja engine.

- One extension API: `wg_contracts.Extension` (`BaseExtension` is the same class; `BasePlugin` subclasses it). Methods named after lifecycle events run as hooks on any extension, also when it is enabled as `"module:Class"`; methods also registered with `register_build_hooks` run once. The extension guide, plugin tutorial and architecture notes (fa/en) describe the one class.

- Coupons: percent or fixed-amount codes (in rial for IRR) with a start and end date, a minimum order, a usage limit and a currency, managed in the studio (**Coupons**, Jalali or Gregorian dates) and the Django admin. The cart has a coupon field with a preview (`POST /coupons/check`); checkout takes only the code (`coupon`) and the runtime works out the discount from its own subtotal, before tax and shipping, rounded down to a whole rial; `discount`/`discount_amount` from the browser are refused. Uses are counted with one conditional update inside the checkout transaction (no overselling the last use) and a cancelled order gives its use back. Refusals are HTTP 400 `invalid_coupon` with a `reason` the cart shows in fa/en. The order records `coupon_code` and `discount_amount`, shown on the order status page and API, in the order e-mails and the studio, and sent with the payment and accounting events (migration `runtime.0007`). `wg_contracts.l10n.jalali_to_gregorian` is new.

- Studio roles: besides the owner, **editor** (`studio_editor`: pages and posts, images, trash and building, not publishing) and **order manager** (`studio_orders`: the orders only). Views check a capability, each user sees only their sections and other pages answer 403. The owner manages users on a new **Users** page: one-time invite links for a role (shown once, only a hash stored, 7 days, cancellable), role changes and turning accounts off or on; nobody edits their own account and the last active owner stays. Every role signs in under the same sign-in limit, and wrong invite links count as failures. A new **Activity** page shows the studio's own log (`StudioAuditEvent`; works without the shop and still also writes to the runtime's audit log): sign-ins, page saves, uploads, shop changes, invites and role changes (migration `wg_studio.0003`).

- Several sites in one runtime/studio process: `WG_SITES_FILE` lists the sites (key, `config.yaml`, hosts, path prefix, default) and `SiteMiddleware` picks one per request by host, then the longest path prefix, then the default (404 otherwise); path sites keep their prefix in every generated URL. Products, variants, stock, orders, payments, coupons, the outbox, the audit log, studio builds and studio activity carry a `site_key` and every query sees only the active site, so slugs, SKUs and coupon codes are now unique per site (migrations `runtime.0008`, `wg_studio.0004`). Integration and payment settings, the studio's site folder, trash and backups, the accounting export (`orders.<key>.jsonl` or `sites/<key>/`) and studio publishing (`WG_STUDIO_PUBLISH_DIR/<key>`) follow the site; outbox events and builds run in the site they were made in. Users and roles are shared by all sites. Existing single-site data is moved with `manage.py assign_site_data <key>` (a dry run unless `--apply`), and `check --database default` warns while rows have no site. Without `WG_SITES_FILE` nothing changes.

Gap fixes after the Phase 4b audit: a CI build benchmark, an `/admin/`
sign-in limit, Persian reference documentation, the studio in a plain
`docker compose up`, an accessibility pass, media uploads in the studio,
and one version per finished phase.

### Added

- Build benchmark in CI (item 0.5): a 1,000-post site from the `blog` starter, with its default plugins (SEO, indexes, keywords, sitemap, tags/categories, feeds), must build in under 20 seconds on every runner. It takes about 1 second on a laptop; the 400-post keyword-extractor guard stays.

- Sign-in attempt limit on the runtime's `/admin/` (item 0.7), with the studio's design: failed sign-ins are counted per account and per IP address in the database (`AdminLoginThrottle`, migration `0005`); 5 per account or 20 per address within 15 minutes lock sign-in for 15 minutes (HTTP 429, fa/en message), even with the right password. Settings `WG_ADMIN_LOGIN_MAX_FAILURES`, `_IP_MAX_FAILURES`, `_WINDOW`, `_LOCKOUT` (falling back to the studio's `WG_STUDIO_LOGIN_*`); events go to the audit log; `manage.py admin_unlock --user/--ip/--all` lifts a lockout. The counting engine moved to `wg_contracts.login_limits`, shared by the studio and the admin.

- Persian reference documentation (item 2.1): `CHANGELOG.fa.md`, `CONTRIBUTING.fa.md`, `ARCHITECTURE.fa.md` and a `.fa.md` twin of every file in `docs/user`, `docs/developer` (with `modules/`), `docs/api` and `docs/examples`, each linked to and from its English file and listed in `docs/index.md` (which no longer calls the reference docs English only). `tests/test_docs_parity.py` now checks every twin: it exists, has the same `##` sections and code examples (the changelog also the same versions and subsections), links both ways, is written in Persian and its relative links resolve. `docs/developer/RELEASE_CHECKLIST.md` is rewritten for the seven packages, the shared version, both changelogs and the CI checks; tags, GitHub Releases and PyPI uploads are listed as not set up yet.

- Accessibility checks (item 2.7): `scripts/check_accessibility.py` checks built HTML for `lang`/`dir`, one `<main>` with a skip link to it, page `<header>`/`<footer>` landmarks, named `<nav>`s, `alt` on images, labels on form controls, names on links and buttons, one `<h1>` without skipped levels, positive `tabindex`, duplicate ids and broken `aria-*` references (exit code 1 on problems). `tests/test_accessibility_checks.py` runs it on every bundled theme with the blog and store starters in English and Persian, on the demo site and on every studio page in both languages, and checks the studio colours (4.5:1 text, 3:1 focus outline) and the shop islands. The theme author guide (fa/en) lists the rules.

- Studio image uploads (3.3): an **Images** page, an **Add an image** box on every page and post (product pages get it in `images`, other pages at the end of the text) and pictures for shop products (`Product.metadata["images"]`, carried by the catalog snapshot). Files go to `source/assets/uploads/` with safe Latin names plus a content hash; JPEG, PNG, GIF, WebP and AVIF only, checked by their bytes, up to `WG_MEDIA_MAX_BYTES` (5 MB). The runtime's `MediaAsset.media_file` uses the same checks and names.

### Changed

- Leftovers cleaned up (item 1.11): the deprecated `BlogIndexerPlugin` is removed (use `CollectionIndexerPlugin`; nothing in the repository still used it). `FrontendCustomizer` stays as the documented, tested example of the context and CSS/JS injection hooks. The open TODOs in `styles/styles.css` and the keyword extractor are resolved (the tag-priority order is the keyword weighting).

- Each finished roadmap phase is now recorded as its own version in this changelog (0.4.0 Phase 1, 0.5.0 Phase 2, 0.6.0 Phase 4a, 0.7.0 Phase 3, 0.8.0 Phase 4b, 0.9.0 this gap-fix round). All seven packages move together to 0.9.0 with matching `==` pins; `scripts/bump_version.py NEW` rewrites every version and pin in one step, and a test checks that they agree. No git tags or releases are made.

- The studio is part of a plain `docker compose up` (item 2.2): `compose.studio.yaml` is merged into `compose.yaml` and removed (drop it from `COMPOSE_FILE` if you added it), the site source and the published site are always on the `site-source` and `site-www` volumes, and `WG_STUDIO_ENABLED=False` turns the studio off. **First-run owner setup:** the owner is no longer created with a generated password; `init-secrets` writes a one-time `studio_setup_code` instead, and `/studio/setup/` asks for it, a user name and a new password (Django password rules, an existing account name is refused), creates the owner and signs them in, then closes for good once an owner exists. Wrong codes count against the sign-in limit; the runtime log points at the code until the owner exists; `WG_STUDIO_SETUP_CODE(_FILE)` enables the same page outside Docker. The Docker and studio guides (fa/en) explain the first run and how to lift a studio or admin lockout (`studio_unlock` / `admin_unlock` through `python -m wg_runtime.container manage`).

- Accessibility pass (item 2.7). Pages have one `<h1>`: the layout prints the title, and the build now drops a Markdown `# Title` that repeats it and moves the other body headings one level down (`core.headings`; `wg new`, the starters and the demo all wrote such a duplicate). Shop islands: each cart row's **Remove** button names its product, removing a row keeps keyboard focus in the cart, the cart total is announced, gallery thumbnails say which picture is shown (`aria-pressed`) and the order number field has a visible label. Studio: a page footer landmark, help texts linked to their fields (`aria-describedby` pointed at nothing), a blue focus outline with 3:1 contrast instead of the yellow one, announced messages and a reduced-motion rule.

- The `store` starter's products use the `product` layout, so their pictures, price and buy buttons show on the page.

- The runtime now sets Django 6.1's `MAILERS` instead of the deprecated `EMAIL_*` settings. The operator environment is unchanged (`WG_SMTP_*`, `WG_SMTP_PASSWORD_FILE`, `WG_EMAIL_*`).

### Fixed

- The other four bundled themes are responsive too (`editorial-ledger`, `docs-basic`, `midnight-zine`, `sunlit-notes`). Their headers were 380-510 px tall at 320 CSS px with the whole masthead, navigation and search stacked; they now use the same no-JavaScript menu as `minimal-blog` (a labelled checkbox, "Menu" / «منو», keyboard-operable, hidden decorative masthead lines on narrow screens) and are 62-106 px tall closed. Hero and cover blocks no longer cut off long words and URLs, single-column grids use `minmax(0, 1fr)` so one long word cannot widen the whole page (it used to in Persian `midnight-zine`), tables scroll inside their own box in every theme (they widened the page in `editorial-ledger`, `sunlit-notes` and `docs-basic` even on desktop), and sticky headers stop sticking in short viewports such as 400% zoom. `tests/test_theme_responsive.py` now checks all five themes (CSS patterns and the built menu markup in English and Persian) and `scripts/check_accessibility.py` requires a labelled menu toggle.

- Responsive `minimal-blog` theme (the artart.dev example): a compact disclosure menu on narrow screens (a labelled checkbox, no JavaScript, keyboard-accessible; the bar stays one row so it still fits at 320 CSS px / 400% zoom), fluid type with `clamp`, grids that use `minmax(min(…, 100%), 1fr)` so cards stack instead of overflowing, images and long words or URLs wrap, and `pre` / highlighted code scroll inside their own box. The same `auto-fit` grid fix is in the other bundled themes. Built pages must include a viewport meta (`scripts/check_accessibility.py` and a static theme CSS test).

- Stale English reference docs corrected while translating them: the developer guide lists the six packages and plugin discovery through `extensions.enabled`, the user guide has no duplicate section and the right package list, `creating-themes.md` uses `theme.yaml` and `lang`/`dir`, the plugin-manager and config module pages no longer describe the old `plugins:` list, `CONTRIBUTING.md` uses `scripts/install_editable.py`, and the troubleshooting and runtime guides explain how to lift an admin or studio sign-in lockout.

## [0.8.0] - 2026-12-04

Phase 4b of the roadmap: the seller flow of the optional shop. Stock is
reserved at checkout, card-to-card payment works end to end, money and
dates are shown in rial and Jalali everywhere, and order e-mails go out.

### Added

- Stock reservation at checkout and a multi-item cart (4.7). The runtime
  prices every line itself, merges repeated SKUs and, in the transaction
  that creates the order, locks the stock rows (`select_for_update`) and
  moves the ordered quantity from available to reserved, with a stock
  history entry per line. Too little stock refuses the whole order (HTTP
  409, `code: out_of_stock`) and writes nothing. Cancelling an order (or a
  refund before it is sent) releases the reservation, marking it sent uses
  it, a failed payment keeps it; unpaid orders are still never cancelled
  automatically. Variants without a stock record are not limited. On the
  site, **Add to cart** collects products (the same product again raises
  its quantity), the `commerce/cart` block lists them with quantity,
  **Remove**, an estimated total and one **Checkout** for all lines, and
  the store starters get a `/cart/` page. Cart and checkout labels are
  translated (fa/en).

- Card-to-card payment flow, end to end (4.8). The store starters now use
  card-to-card (`commerce.payment.manual`) by default; the Shaparak-like
  mock stays as a commented development-only provider. The order status
  island shows the order lines, the total, the amount to transfer, the card
  number, account holder, bank and note, and asks for the order number in
  the transfer description; the shopper enters nothing. The studio has a
  **Card-to-card** page that saves these details to `config.yaml`
  (comments kept, backup first, audited, card number normalised from
  Persian digits) and the order page labels them. Only the seller confirms
  the payment. The runtime reloads its integrations when `config.yaml`
  changes, and `WG_RUNTIME_ADAPTER_PROVIDERS` can be set from the
  environment so a new gateway (a class implementing
  `PaymentProviderAdapter`) needs no core change; the docs say so and that
  the mock gateway is dev-only.

- Shop money and date display (4.9): the islands script gets `formatDate`
  (Jalali on Persian sites, Persian digits, a port of
  `core.l10n.gregorian_to_jalali`) and the order status shows the order
  date in the visitor's time zone; the cart, checkout, order status blocks
  and starter pages use translated (fa/en) labels instead of hard-coded
  English; studio quantities, stock numbers and stock history dates use
  Persian digits and Jalali dates in the Persian panel. Rial stays the
  default everywhere; Toman only with `site.currency_display: toman`.

- Order e-mails (item 4.11): order placed, paid and sent, to the shopper and the seller, in Persian or English (rial, Jalali dates, card-to-card instructions in the first e-mail). Off unless `WG_EMAIL_NOTIFICATIONS=True`; SMTP settings and password only from the environment (`WG_SMTP_*`, `WG_SMTP_PASSWORD_FILE`). Sent once per order and kind through the outbox and Celery, synchronously when the broker is unreachable or `WG_EMAIL_SYNC=True`; SMTP errors are retried and never fail a checkout. The cart has an optional e-mail field (`metadata.customer_email`, validated).

- Studio sign-in limit: failed sign-ins are counted per account and per IP address in the database (5 and 20 within 15 minutes by default, then a 15-minute lockout that also refuses the right password, HTTP 429, fa/en message). Configurable with `WG_STUDIO_LOGIN_MAX_FAILURES`, `WG_STUDIO_LOGIN_IP_MAX_FAILURES`, `WG_STUDIO_LOGIN_WINDOW` and `WG_STUDIO_LOGIN_LOCKOUT` (`0` turns a limit off); behind a proxy the client address comes from `X-Forwarded-For` with `WG_NUM_PROXIES`. Failures, lockouts and refused attempts are logged and written to the shop's audit log; `studio_unlock` lifts a lockout.

### Changed

- `GET /orders/<id>` returns only the public payment keys of the order
  metadata (`payment_method`, `payment_instructions`) plus `created_at` and
  `awaiting_seller_confirmation`; what the customer entered at checkout is
  no longer exposed to anyone who knows the order id.

- The digits, money and Jalali date helpers moved from `core.l10n` to
  `wg_contracts.l10n` (no dependencies) so the order runtime and the studio
  format amounts and dates without wg-core; `core.l10n` re-exports them
  unchanged and keeps the slug helpers.

- The accounting export no longer goes into the published output (4.10).
  The default is `runtime-data/accounting/accounting-export.jsonl` next to
  `config.yaml` (`WG_RUNTIME_DATA_DIR` moves it, Compose sets it to the
  `runtime-data` volume; `WG_ACCOUNTING_EXPORT_FILE` names the file). An
  integration `output_file` inside `build.output_directory` is a
  configuration error, and the runtime refuses to write the export inside
  the build output or the studio's publish folder. The starters and the
  demo config drop `output_file: ./output/runtime/accounting-export.jsonl`;
  `runtime-data/` is git-ignored.

- The demo site now uses card-to-card by default (`config.yaml` and the sample products). The bundled Shaparak-like gateway stays in the config as a development-only provider; the card details are placeholders (`0000-0000-0000-0000`).

### Fixed

- Processing an outbox event now runs in a transaction, so `select_for_update` works on PostgreSQL from Celery tasks.

- Order-status island tests read Node's output as UTF-8, so Persian digits and Jalali dates no longer fail on Windows (cp1252).

## [0.7.0] - 2026-12-04

Phase 3 of the roadmap: `wg-studio`, a Persian-first web panel for the
site owner (pages, posts, products, orders, settings, build, publish and
backups). The roadmap planned Phase 3 as 0.6.x; Phase 4a was finished
first, so Phase 3 is 0.7.0.

### Added

- `wg-studio`, a self-hosted web panel (Phase 3.1): a separate Django app
  (`pip install "website-generator[studio]"`, no shop needed) with one
  owner role (`studio_owner` group or superuser; other accounts cannot sign
  in), Persian right-to-left by default with an English switch (cookie,
  POST only; the browser language does not override Persian), gettext
  catalog checked by `scripts/studio_messages.py --check`. `wg studio`
  runs it on `127.0.0.1:8790`, `wg studio create-owner NAME` creates the
  owner (password from the prompt or `WG_STUDIO_OWNER_PASSWORD(_FILE)`),
  `wg studio check` runs Django's checks. With `wg-runtime` installed the
  runtime serves it at `/studio/` (`WG_STUDIO_ENABLED=False` turns it off).
  Settings are env-only (`WG_STUDIO_SITE_DIR`, `WG_STUDIO_DATA_DIR`, ...).
  The `package-core` CI job adds the studio and checks `wg_commerce` stays
  out (`smoke_install.py --profile studio`). Docs: `docs/en/studio.md`,
  `docs/fa/studio.md`. `wg_runtime.envconfig` moved to
  `wg_contracts.envconfig` (the old import still works). Existing checkouts
  re-run `python scripts/install_editable.py`.

- Studio pages and posts (Phase 3.2): list the Markdown files of each
  collection, create one (the same file as `wg new`, now shared through
  `core.content_files`), edit title/slug/summary/date/draft, other front
  matter as YAML and the Markdown body, and preview the body with the
  build's Markdown settings in a sandboxed frame. Only `.md` files inside a
  collection folder can be opened; a file changed on disk since it was
  opened is not overwritten; nothing is deleted.

- Studio products (Phase 3.3, with `wg-runtime`): list, create and edit
  products and variants and set the stock available to sell. Stock changes
  record an `InventoryAdjustment` and an audit event through the new
  `wg_runtime.runtime.inventory` module, which the Django admin now uses
  too; a change is refused when an order moved the stock after the page was
  opened, and reserved stock is left to orders. Prices show in rial (Toman
  only with `site.currency_display: toman`); new variants on a Persian site
  default to `IRR`. Shop URLs exist only when the runtime is installed.

- Studio orders (Phase 3.4, with `wg-runtime`): order list with a status
  filter and order pages (items, totals in rial, payment instructions,
  checkout details, status history; dates in `WG_STUDIO_TIME_ZONE`, Jalali
  in Persian). The only status changes are POST actions through the
  runtime services and state machine: "Payment received" for card-to-card
  orders (`confirm_manual_payment`), "Mark as sent" (new
  `mark_order_fulfilled`, paid -> fulfilled) and "Cancel this unpaid order"
  (`cancel_unpaid_order`). No direct status edit, no GET that changes
  anything, no automatic cancellation.

- Studio site and theme settings (Phase 3.5): site name, language,
  direction, IRR display (rial default, Toman opt-in) and theme in
  `config.yaml` (no other key is touched); preset and design tokens in
  `theme.settings.yaml` (only values that differ from the theme default,
  CSS break-out characters refused); list `site-theme/` overrides and copy
  a theme file there. `wg theme eject` and the studio share
  `core.theme_locator.eject_theme_file`, which now refuses paths outside
  the theme. YAML saves drop comments, so the previous file is copied to
  `<data dir>/backups/` first.

- Studio build button (Phase 3.6): **Build now** starts
  `python -m wg_studio.worker build` (the normal `Project.build()` /
  `BuildPipeline`, no Django in the worker) in the site folder from a
  background thread; the run page streams the log, refreshes itself and
  ends with succeeded or failed. Runs are stored in a new `StudioRun` model
  (migration `wg_studio 0001`); one run at a time; runs left running by a
  restart are marked failed after an hour.

- Studio publish button (Phase 3.7): **Publish now** builds and deploys
  through the `core.deploy` API (the same adapters and checks as
  `wg deploy`; secrets only from the environment) in the studio worker,
  with the same run log. `WG_STUDIO_PUBLISH_DIR` adds a `this_server`
  (`same_server`) target for the run without writing `config.yaml`.
  New `compose.studio.yaml` turns the studio on in Docker Compose: site
  source and published site on volumes, nginx serves `html/current`, the
  runtime image includes `wg-studio`, and the studio owner is created on
  first start with a generated password (`studio_owner_password` secret).
  Without the override the stack is unchanged and the studio is off.

- Studio backup (Phase 3.8): **Download a backup** (owner only, POST)
  returns a zip with `site/` (the site tree without build output, `.git`,
  virtual environments, `.env`, caches, `*.sqlite3`, keys and the studio
  data folder), `database.json` (`dumpdata` with natural keys), a manifest
  and `RESTORE.txt`. Restore steps (fresh database, `migrate`, `loaddata`)
  are in `docs/en/studio.md` / `docs/fa/studio.md`; a test restores a
  backup into an empty database.

- Studio: pages, posts and theme overrides can be deleted. The studio asks first, then moves the file to a recoverable trash (`<data dir>/trash/`), where it can be put back (never over a newer file) or deleted for good.

- Studio: products and variants can be deleted after a confirmation page. One that an order line uses, or that has reserved stock, is archived instead (unpublished, refused at checkout, still linked from its orders) and can be taken out of the archive; the rules live in `wg_runtime.runtime.catalog_removal` and every step is audited. Orders still cannot be deleted; they are cancelled or refunded through the state machine.

- Studio: the owner can correct reserved stock on a variant page. The change is made under a row lock (`select_for_update`) with the numbers the page showed, can never go below zero, and goes below what open orders need (waiting for payment, or paid and not sent) only with an explicit confirmation, which the stock history and audit log record. New runtime helpers: `inventory.set_stock`, `inventory.open_order_demand`.

### Changed

- Studio: site and theme settings saves keep the YAML file's comments, key order, blank lines, quotes and indentation (ruamel.yaml round-trip, new pinned dependency `ruamel.yaml==0.19.1` of wg-studio, also in `requirements.txt` and `docker/requirements.txt`). The previous file is still copied to the studio's backups folder, and a file that is not a YAML mapping is left untouched.

- Studio: saving a page or post keeps the front matter's comments, key order, quotes, blank lines and indentation (the same ruamel.yaml round-trip as the settings saves); only changed keys are rewritten, removed keys are dropped and new keys go at the end. If the front matter cannot be edited in place, it is written fresh as before. `core.content_files` gains `plain_value` and `join_front_matter`.

### Fixed

- Studio backups now also work in the standalone studio (without the admin app); the database dump only skips apps that are installed.

- CI: `scripts/install_editable.py` and the Code Quality workflow install wg-commerce before wg-runtime, which depends on it; the editable installs failed on a fresh machine ("No matching distribution found for wg-commerce==0.3.0"). A test now checks that both follow the dependency order.

## [0.6.0] - 2026-12-04

Phase 4a of the roadmap: the shop became an optional extension.
`pip install website-generator` installs the static generator only; the
shop comes with `website-generator[commerce]` or `[all]`.

### Changed

- Commerce decoupling (4.1): `wg-core` no longer puts `page_price`,
  `page_compare_price`, `page_price_display`, `page_compare_price_display`,
  `page_currency` or `page_availability_label` in every page context. The
  `wg-commerce` extension now registers a `CommercePlugin` that adds them
  (same values as before), so sites with commerce render unchanged and
  sites without it carry no shop keys. `format_price_display` moved from
  `core.presentation` to `wg_commerce.presentation`.

- Commerce decoupling (4.2): the collection indexer in `wg-core` no longer
  renders prices, stock or the "Buy now" link. A new `collection_card`
  collect event lets extensions add `meta` and `actions` HTML to listing
  cards; the `wg-commerce` plugin uses it for prices, stock and "Buy now" in
  collection, tag and category listings (same markup as before).
  `plugins.collection_indexer.is_commerce_enabled` and `is_product_page`
  were removed from core.

- Commerce decoupling (4.3): `core.discovery.RuntimeCatalogIngestor` is
  gone. Core keeps fetching the catalog snapshot through `CatalogSourcePort`
  and now asks extensions for the entries of a file-less collection with the
  new `load_collection_entries` collect event (`ExternalCollectionLoader`
  makes the pages). Product normalisation (sku, price, variants, ...) moved to
  `wg_commerce.catalog`. **Breaking:** a `type: runtime_catalog` collection
  now needs `wg-commerce` in `extensions.enabled`; without it the build logs
  a warning and the collection stays empty.

- Commerce decoupling (4.4): **`pip install website-generator` now installs
  the static generator and CLI only** (`wg-core`, `wg-themes`,
  `wg-contracts`). New extras: `[commerce]` (wg-commerce), `[runtime]`
  (wg-runtime + wg-commerce) and `[all]`. `wg-runtime` now declares its
  `wg-commerce` dependency (its default adapters come from it). `wg runtime
  mock|django` and `wg init --starter store*` print the extra to install when
  the package is missing, and an enabled but missing `wg-commerce`
  extension logs the same hint. `wg runtime django` finds `manage.py` in the
  installed `wg_runtime` package, not only in a source checkout.

- CI: the `package` job is now two jobs. `package-core` installs the
  default `website-generator` from the built wheels, fails if
  `import wg_commerce` works and builds the blog starter; `package-shop`
  installs `website-generator[commerce,runtime]` and builds the store
  starter. `scripts/smoke_install.py` has `--profile core|shop`.

- Commerce decoupling (4.5): the `product` layout moved from the
  `minimal-blog` theme to `wg-commerce` (`templates/layouts/product.html`),
  and the cart, checkout button, order status, product gallery and variant
  panel code moved from `core/frontend_manager.py` to
  `wg_commerce/islands/commerce.js`. The core islands script now has a small
  registry (`window.wgIslands.register(component, mount)`, `onReady`) and
  includes the `islands/*.js` of every enabled extension. Layouts missing
  from `theme.yaml` resolve to `layouts/<name>.html` (theme first, then
  extensions, then the `document` fallback), so product pages work with
  every theme when `wg-commerce` is on. Generic `product.story` and
  `product.variant_note` strings were added to the core catalogs; the
  `minimal-blog` wording still overrides them. Shop pages render the same
  HTML as before; only `wg-islands.js` changed.

- Commerce decoupling (4.6): the `blog`, `docs` and `portfolio` starters no
  longer write empty `runtime`, `integrations` or `frontend` sections. The
  `store` and `store-ir-payments` starters moved to `wg_commerce.starters`
  and are found through a new `wg.starters` entry-point group (any package
  can add starters). Without `wg-commerce`, `wg init --starter store` prints
  the `pip install "website-generator[commerce]"` hint and creates nothing.
  Re-run `python scripts/install_editable.py` in existing checkouts so the
  new entry points are registered.

## [0.5.0] - 2026-12-03

Phase 2 of the roadmap: one plugin/extension system, real SEO, accessible
themes, live reload, `wg deploy`, a Docker Compose stack and bilingual
user guides.

### Added

- One plugin/extension system. Plugins and extensions are enabled in one
  list, `extensions.enabled` (built-in plugin class names, `module:Class`
  references, or extension packages, in load order). Extensions can ship
  plugins (`register_plugins`) and template engines
  (`register_template_engines`); `wg-sitemap` now brings the
  `SitemapPlugin`. Every lifecycle event goes through one dispatcher
  (`core.hooks.HookBus`): plugins first, then extension build hooks, with the
  same arguments (each hook gets only the ones it names) and one error policy
  (strict builds raise `PluginError` for extension hooks too). One event list:
  `wg_contracts.hooks.LifecycleEvent`.

- Template engines are separate adapters: theme helpers live once in the
  engine-neutral `engines.helpers`; `build.template_engine: jinja` selects an
  optional Jinja2 engine (`pip install "wg-core[jinja]"`) with the same
  helpers. A theme's `engine:` must match the configured engine.

- Real SEO in the `wg-seo` extension (it was a placeholder): per-page
  `<title>` (`seo.title_template`), meta description with fallbacks,
  canonical URL with `site.base_path`, Open Graph and Twitter cards,
  `og:locale` and hreflang alternates (front matter `translations`, site-wide
  `seo.alternates`), JSON-LD (`WebSite`, `BlogPosting`, `Product` with an
  `Offer` when `wg-commerce` is on, `BreadcrumbList`), `noindex`, and a
  `robots.txt` that points at the sitemap. Configured with `seo:` in
  `config.yaml` and `seo:` in front matter. All five themes print it with
  `{{ seo_head|safe }}` (and keep plain title/description/canonical tags
  without the extension); new starters enable `wg-seo`.

- Theme accessibility: every theme has a "Skip to content" link, a
  `<main id="main-content">` target, `aria-current="page"` on the current
  navigation link (themes get `item.is_current` / `item.is_section`),
  visible `:focus-visible` outlines, a `prefers-reduced-motion` rule and
  decorative numbering hidden from screen readers. The checkout feedback is
  an `aria-live` status. `wg theme create` scaffolds the same.

- Live reload: `wg serve --watch` rebuilds on every save and reloads open
  browser tabs (a Server-Sent Events stream at `<base_path>/__wg/livereload`;
  the reload script is added to served HTML only, never to `output/`).
  Watching uses file-system events through the optional `watchdog` package
  (`wg-core[watch]`) and falls back to polling (`--poll`, `--interval`).
  Bursts of saves are debounced into one rebuild, rebuilds are incremental
  (`--full` for a complete build), editor temp files and the output folder
  are ignored, the watched paths include locales, asset and template folders,
  and a failing rebuild no longer ends the session. `wg serve --host` sets
  the bind address.

- `wg deploy`: build and publish to a target from `deploy.targets` in
  `config.yaml`, with `--dry-run`, `--list`, `--json` and `--no-build`.
  Adapters: `same_server` (copy into a web root with a swap, then run
  `reload_command`), `github_pages` (push the output to `gh-pages` with
  `.nojekyll` and an optional `CNAME`; checks that `site.base_path` matches
  the project site) and `cloudflare_pages` (`wrangler pages deploy` with
  `CLOUDFLARE_API_TOKEN` from the environment, never `npx` downloads, or a
  git push to a Pages-connected repository). The same Python API,
  `core.deploy.deploy(config, target)`, returns a `DeployResult` for the
  upcoming panel; extensions can register adapters. Secrets are only read
  from environment variables, refused in `config.yaml`, and redacted from
  commands, logs and results.

- Docker Compose stack: `docker compose up` builds the site into an nginx
  image (`web`, site on :8000, runtime proxy on :8787) and runs the Django
  runtime with gunicorn on PostgreSQL. An `init` job generates the Django
  key, the payment-callback secret and the Postgres and first-admin
  passwords into a volume (nothing hard-coded); a `worker` profile adds
  Redis, a Celery worker and beat. Images install only exact-pinned wheels
  from `docker/requirements.txt` (no npm, CDN or GitHub), from PyPI, a
  mirror (`PIP_INDEX_URL`) or an offline `docker/wheelhouse/` filled by
  `scripts/download_wheelhouse.py`; base images can come from a registry
  mirror. Guide in English and Persian: `docs/en/docker.md`,
  `docs/fa/docker.md`.

- Runtime settings read secrets from `*_FILE` variables
  (`DJANGO_SECRET_KEY_FILE`, `WG_PAYMENT_CALLBACK_SECRET_FILE`,
  `RUNTIME_DATABASE_PASSWORD_FILE`), accept `RUNTIME_DATABASE_URL`
  (`postgres://…` or `sqlite:///…`), `RUNTIME_STATIC_ROOT` and
  `RUNTIME_DATABASE_CONN_MAX_AGE`. `python -m wg_runtime.container` is the
  image entrypoint (`init-secrets`, `serve`, `worker`, `beat`, `manage`).
  New `wg-runtime` extras: `postgres` (psycopg 3.3.9) and `server`
  (gunicorn 27.0.1).

- `scripts/audit_dependencies.py` also audits `docker/requirements.txt`.

- CI: test coverage (`pytest-cov`, configured in `[tool.coverage.*]`,
  fails below 80%; the report is uploaded as an artifact), a `package`
  job that builds the wheels and installs them into a clean virtual
  environment on Linux and Windows and runs `scripts/smoke_install.py`
  (`wg --help`, `wg init`, `wg build`), and a manual
  **TestPyPI trial install** workflow that installs a release from
  TestPyPI and runs the same smoke test. No workflow publishes or uses
  secrets.

- Bilingual user guides: `docs/en/` and `docs/fa/` with the same nine
  chapters (overview, install and CLI, first site, configuration, SEO,
  shop and runtime, deploy, Docker Compose, running in Iran), a language
  index at `docs/index.md` and links from the README in both languages.
  `tests/test_docs_parity.py` keeps the two trees in step (chapters,
  sections, code examples, cross-links, working relative links).

- `wg-themes` package: the five bundled themes (`minimal-blog`,
  `editorial-ledger`, `midnight-zine`, `sunlit-notes`, `docs-basic`) ship
  as package data and register under the new `wg.themes` entry-point
  group, so a pip-installed `wg build` works without a `themes/` folder.
  `wg-core` and `website-generator` depend on it. Other packages can ship
  themes through the same entry-point group.

### Changed

- Deprecated (still working): the top-level `plugins:` list (move the names
  into `extensions.enabled`) and importing `BaseExtension` from
  `extensions.base` (use `wg_contracts.extension`). The demo, starters and
  docs use the new list.

- Theme colours meet WCAG AA contrast (4.5:1) for text, muted text and
  links: muted text in `minimal-blog`, `editorial-ledger` and `sunlit-notes`,
  the `sunlit-notes` accent and the demo accent were adjusted.

- The demo store reads like a real shop: product, home, order and
  collection copy no longer talks about runtimes, islands, adapters or "the
  demo", and the product layout dropped "Static presentation,
  runtime-backed checkout.", "Local mock checkout is ready." and "Why it
  belongs in the demo". Shopper-facing checkout messages no longer mention
  runtimes or `redirect_url`.

- Every GitHub Actions workflow runs with `permissions: contents: read`.

- The CLI imports the build pipeline, Django and Celery only inside the
  command that needs them: `import cli` dropped from about 370 ms to
  15 ms and `wg --help` no longer loads Django. Names such as
  `cli.BasePathRequestHandler` still import (lazily).

- The bundled themes moved from `themes/` to
  `packages/wg-themes/wg_themes/themes/`. Themes are looked up in the
  project's `themes/<name>/` first (a folder needs a `theme.yaml` or
  `layouts/`), then in installed theme packages (`core.theme_locator`).
  Projects that kept their own copy of a bundled theme keep using it.
  `scripts/install_editable.py`, the Dockerfile and CI install `wg-themes`,
  and the smoke test no longer copies themes by hand.

- GitHub Actions: `actions/checkout`, `actions/setup-python` and
  `actions/upload-artifact` bumped to v7, which run on Node 24 (the
  Node 20 deprecation warning is gone).

### Fixed

- README "Useful references" pointed at doc paths that no longer exist.

- The Code Quality (pylint) workflow failed with `E0611 no-name-in-module`
  because a test imported `BasePathRequestHandler` from `cli`, where it is
  now loaded lazily; the test imports it from `core.devserver`.

## [0.4.0] - 2026-12-03

Phase 1 of the roadmap: Persian and right-to-left sites, correct
incremental builds, pagination, tags and feeds, `site.base_path`, a
self-hosted font and fa/en string catalogs.

### Added

- `site.base_path` (e.g. `/repo`) for sites served under a sub-path such as a
  GitHub Pages project site. It defaults to the path of `site.base_url`.
  Page URLs, navigation, theme styles and scripts, images, root-relative
  links in Markdown, the islands script, the runtime manifest URL and the
  sitemap all carry the prefix. Themes get the `{% relative_url %}` and
  `{% absolute_url %}` tags, and `wg serve` serves the site under the prefix.

- Persian and right-to-left sites: `site.language: fa` (or
  `wg init --language fa`) gives `<html lang="fa" dir="rtl">` in every theme,
  Jalali dates with Persian digits, and IRR prices shown in rial
  (`۳٬۲۹۰٬۰۰۰ ریال`) in the static pages and in the islands script (which
  no longer hard-codes `en-US`). `site.currency_display: toman` is an
  explicit opt-in. New settings `site.direction`, `site.locale`,
  `site.digits`, `site.calendar`, `site.currency_display` (all `auto`). Themes get the
  `format_date`, `format_money`, `format_number`, `localize_digits` tags and
  the `persian_digits`, `latin_digits`, `jalali`, `iso_date` filters
  (`core/l10n.py`, no new dependency).

- Readable Unicode slugs: `سلام دنیا` -> `سلام-دنیا` (was `slm-dny`), with
  ZWNJ removal, Arabic -> Persian ی/ک and Latin digits.
  `content.slug_style: ascii` restores ASCII-only slugs.

- String translation: theme and generated-page UI strings come from fa/en
  JSON catalogs (`core/locales/`, `<theme>/locales/`, `<site-theme>/locales/`,
  `<project>/locales/`, `site.translations`), printed with
  `{% t "key" %}` in templates. All five themes ship Persian and English
  catalogs; the islands script gets its messages (cart, checkout, order
  status) from the same catalogs. The runtime has Django gettext
  groundwork: `LANGUAGES` fa/en, `LocaleMiddleware`, `RUNTIME_LANGUAGE_CODE`,
  translated status labels, and `scripts/compile_messages.py` to compile
  `.po` files without GNU gettext.

- Self-hosted Vazirmatn (v33.003, SIL OFL 1.1, license shipped next to the
  font) for Persian sites (`site.font: auto|vazirmatn|none`). Built sites
  make no requests to Google Fonts, unpkg or jsDelivr.

- `experimental.tailwind.binary` (standalone Tailwind CLI) and
  `experimental.tailwind.allow_npx`.

- Pages can leave the sitemap with `sitemap: false` (or `noindex: true`)
  in their front matter; the demo's order-confirmed and payment-failed
  pages do.

- Pagination for collection indexes (`index.per_page`, default 10;
  `/blog/page/2/`), tag and category pages with overviews
  (`TaxonomyPlugin`, `taxonomies.*`), and RSS 2.0/Atom feeds with head
  links (`FeedPlugin`, `feeds.*`). Feed and listing dates come from the
  pages, so builds are reproducible. New starters and the demo enable both
  plugins.

### Changed

- Relative paths in `config.yaml` are relative to the config file's folder
  (`Config.project_root`), so `wg build --config other/config.yaml` works from
  any working directory.

- Removed the unused typed `Config.schema` (`AppConfig`, `core/config_schema.py`);
  read settings with `config.get("a.b")`.

- Theme stylesheets use CSS logical properties instead of `left`/`right`.

- Dates in theme layouts are rendered with `format_date` inside
  `<time datetime>` (`3 December 2026` instead of the raw `2026-12-03`), and
  product prices with `format_money`.

- Tailwind no longer runs `npx` by default: the build uses the configured
  binary or `tailwindcss` on PATH, otherwise keeps a prebuilt output file
  with a warning; `npx` only with `allow_npx: true`.

- `styles/styles.css` no longer imports Google Fonts.

- `sitemap.xml` is sorted by URL, has no duplicate entries, leaves out
  drafts and the 404 page, writes `<lastmod>` only from valid page dates,
  percent-encodes non-ASCII (Persian) paths, and ends with a newline.

- Page `date` values may include a time of day (`2026-12-03 14:05:30` or
  ISO 8601 with a timezone). Listings, tag/category pages, feeds, sitemap
  `<lastmod>`, `format_date`/`iso_date` and the incremental cache use that
  full datetime. Date-only values are the start of the day; title (then
  path) breaks only exact ties. Naive times are treated as UTC so the
  output does not depend on the machine timezone.

- Faster builds: `runtime/manifest.json` is written once per build instead
  of once per page (`RuntimeManager.get_context()` no longer writes files),
  the shared template context is built once per render pass, and one
  Markdown converter is reused per build. Content files are read in sorted
  order.

- ruff and mypy report zero findings; CI has a strict `lint` job for both.

### Fixed

- Two Phase 1 tests assumed POSIX paths and failed on Windows: an absolute
  path in `resolve_path` is now asserted with `tmp_path`, and write counts
  compare paths via `Path.as_posix()`.

- Persian sites display `IRR` prices in rial (`۳٬۲۹۰٬۰۰۰ ریال`) by
  default; Toman is only shown when `site.currency_display: toman`.

- Incremental builds (`build.incremental`) are correct: template, partial,
  block, translation, theme settings, data file and config changes
  re-render pages; adding or renaming a page refreshes listings; HTML and
  `data/` JSON outputs of deleted or renamed pages are removed (manifest
  version 2 lists every output).

- Site data files in a relative `content.data_dir` failed to load
  (`relative_to` on an absolute path).

- The Markdown processor no longer carries front matter from one page into
  the next page when it is reused.

- `wg runtime mock` (the stdlib development server) now follows the real
  runtime's threat model: prices come from the catalog by SKU, quantities are
  bounded, redirect URLs must match the allow-list, the demo payment callback
  is signed and cannot be replayed, and catalog text is HTML-escaped.

- `manage.py` can be run from inside `wg_runtime/`: the local `celery.py` was
  renamed `celery_worker.py` (it shadowed the real `celery` package). The
  Celery app is still exported as `wg_runtime.celery_app`, and the outbox
  tasks are now actually discovered by workers.

- The installed-environment `pip-audit` check no longer fails on editable
  in-tree installs. `pip-audit --strict --skip-editable` treats the skip
  itself as a failure (`distribution marked as editable`). The audit now
  exports third-party packages with `pip freeze --exclude-editable` and
  audits that file. Locally: `python scripts/audit_dependencies.py`.

- Switching to a theme that lacks a layout (for example `docs-basic` on the
  store demo) no longer fails with `TemplateDoesNotExist: product`. Pages
  fall back to the theme's `document` layout with one warning per missing
  layout; a theme without `layouts/document.html` fails with a clear
  `TemplateError`. Unknown block types are skipped with a warning.

- HTML built in Python (collection index, legacy blog index, navigation
  header) escapes titles, summaries, URLs and metadata, so a title such as
  `<script>` in front matter no longer injects markup.

- The collection index shows "Buy now", prices and availability only when
  the `wg-commerce` extension is enabled, and "Buy now" only for product
  pages; blog and docs indexes no longer show it.

- The minimal-blog footer no longer prints raw Markdown backticks.

## [0.3.0] - 2026-12-03

Phase 0 of the roadmap: security and stability fixes for the commerce
runtime and the build. **This release contains breaking changes**; read the
upgrade notes below.

### Breaking changes

- **Checkout request body** (`POST /checkout/session`): each line is now only
  `{"sku": "...", "quantity": N}`. The server prices the order from
  `ProductVariant` (price, currency, title). Requests that contain `price`,
  `amount`, `total_amount`, `subtotal_amount`, `tax_amount`,
  `shipping_amount` (on a line or on the order) or unknown line fields are
  rejected with 400. The order-level `currency` field was removed.
  `quantity` must be an integer from 1 to `WG_CHECKOUT_MAX_QUANTITY`
  (default 100); at most `WG_CHECKOUT_MAX_LINES` (default 50) lines.
- **Runtime catalog is required for checkout**: every SKU the storefront
  sells must exist as a published `ProductVariant` (same SKU) in the runtime.
  Product variants in Markdown can carry their own `sku`; the bundled
  `minimal-blog` product layout and the islands script send it.
- **Signed payment callbacks are on by default**
  (`WG_REQUIRE_SIGNED_CALLBACKS=True`). A callback changes an order only with
  a valid HMAC-SHA256 signature of `order_id:status:reference` (body/query
  `signature` or `X-Signature` header), or when the payment adapter sets
  `verifies_with_provider = True`. An unsigned `GET /payments/callback` only
  redirects the shopper based on the current order status. `status` no longer
  defaults to `paid`.
- **Production refuses to start** (DEBUG off) without
  `WG_PAYMENT_CALLBACK_SECRET` (at least 32 characters), and signing cannot
  be disabled there.
- **Invalid status transitions** return 409 (webhook) or redirect to
  `failure_url` with `error=invalid_transition` (browser), instead of a 500.
- **Redirect allow-list**: `success_url` / `failure_url` / `status_url` must
  be absolute http(s) URLs on a host listed in `WG_ALLOWED_REDIRECT_HOSTS`
  (defaults to the hosts in `WG_CORS_ALLOWED_ORIGINS`, plus localhost in
  DEBUG; `.example.com` allows subdomains). Others are rejected with 400.
- **Output directory guard**: the build refuses an empty
  `build.output_directory`, the filesystem root, the home folder, the project
  root or any of their parents, and any folder overlapping an input
  (`source`, themes, assets, `.git`, ...). A folder outside the project needs
  the new `--force` flag (`wg build`, `wg serve --build-first`, `wg watch`).
- **Mock payments are development-only**: `ShaparakLikePaymentAdapter` is a
  mock and is refused when DEBUG is off unless `WG_ALLOW_MOCK_PAYMENTS=True`.
- **HTTPS by default in production**: with DEBUG off the runtime redirects to
  HTTPS, marks session/CSRF cookies Secure and sends HSTS (1 year). Opt out
  per setting with `DJANGO_SECURE_SSL_REDIRECT`, `DJANGO_SECURE_HSTS_SECONDS`,
  `DJANGO_SESSION_COOKIE_SECURE`, `DJANGO_CSRF_COOKIE_SECURE`.
- **Python 3.12+ and Django 6.1** are now required.
- `transition_order_status` raises `InvalidTransitionError` (still a
  `ValueError` subclass). `apply_payment_callback` may return `None` as the
  payment attempt for a repeated outcome and raises `InvalidTransitionError`
  / `IntegrationResolutionError` instead of writing a failed attempt.

### Added

- Manual / card-to-card payments (`commerce.payment.manual`): the order is
  created as `pending_payment`, the shopper sees the configured instructions
  (`instructions`, `card_number`, `account_holder`, `bank_name`) on the order
  status page and enters nothing; only the seller confirms the payment.
  Unpaid orders are never cancelled automatically.
- Admin actions on orders: "Confirm manual (card-to-card) payment" and
  "Cancel selected unpaid orders".
- Staff JWT endpoints: `POST /staff/orders/<id>/confirm-payment` and
  `POST /staff/orders/<id>/cancel`.
- Rate limits (HTTP 429): login/refresh 10/min, checkout 30/min, payment
  callback 120/min, order status 120/min; configurable with `WG_THROTTLE_*`.
  `WG_NUM_PROXIES` for correct client IPs behind proxies and
  `RUNTIME_CACHE_URL` for a shared Redis cache.
- Django password validators (min length 10, common, numeric, similarity).
- `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_SECURE_PROXY_SSL_HEADER`.
- The `PaymentProviderAdapter` contract is documented (payloads, the
  `verified`/`amount` result fields and the optional `verifies_with_provider`,
  `requires_manual_confirmation` and `is_mock` flags) so a real gateway is a
  new class only.
- CI: `pip-audit` job; Dependabot for pip, GitHub Actions and npm.
- Tests organised by threat model, output-guard tests, manual payment tests
  and a keyword-extractor benchmark.

### Changed

- Dependencies: Django 6.1.4, djangorestframework 3.18.3,
  djangorestframework-simplejwt 5.5.1, PyJWT 2.15.1, asgiref 3.13.0,
  celery 5.7.0, redis 8.2.0, Markdown 3.11.4, Pygments 2.21.0, PyYAML 6.0.4,
  python-slugify 9.2.0, beautifulsoup4 4.15.0, colorlog 6.12.0 (sqlparse
  0.6.1). `pip-audit` reports no known vulnerabilities.
- Payment callbacks run in one transaction with the order row locked
  (`select_for_update`); the adapter's `verify_callback` now receives the
  order `amount` and `currency`, and an adapter-reported amount that differs
  from the order total is treated as unverified.
- Outbox events are dispatched after the transaction commits.
- The browsable API renderer is only enabled in DEBUG.
- Sitemap: `<lastmod>` is only written for dated pages (reproducible builds)
  and the namespace is the canonical `http://www.sitemaps.org/schemas/sitemap/0.9`.

### Fixed

- Client-controlled prices and negative quantities at checkout.
- Unsigned GET callbacks marking orders as paid.
- Open redirect through `success_url` / `failure_url`.
- Unhandled `ValueError` (HTTP 500) on invalid payment transitions.
- Builds deleting the parent folder with `output_directory: ../`, and
  `Path("")` copying the whole working directory for custom frontend targets.
- O(n^2) `PageKeyWordExtractor` (200 posts took 14 s; 1000 never finished).
- Daily failure of the golden build test caused by `date.today()` in the
  sitemap.

### Upgrade notes

1. Python 3.12+: recreate the virtualenv and run
   `python scripts/install_editable.py`.
2. Create a `ProductVariant` in the runtime admin for every SKU you sell
   (give each Markdown variant its own `sku`).
3. Production environment: set `DJANGO_SECRET_KEY`,
   `WG_PAYMENT_CALLBACK_SECRET` (`python -c "import secrets; print(secrets.token_hex(32))"`),
   `DJANGO_ALLOWED_HOSTS`, `WG_CORS_ALLOWED_ORIGINS` and/or
   `WG_ALLOWED_REDIRECT_HOSTS`; behind a TLS proxy also
   `DJANGO_SECURE_PROXY_SSL_HEADER=True` and `WG_NUM_PROXIES=1`.
4. To take payments now, add a `commerce.payment.manual` provider (see
   `config.yaml`, `card_to_card`) and set `checkout_provider` on products.
5. Local development without signing: `WG_REQUIRE_SIGNED_CALLBACKS=False`
   (DEBUG only).

## [0.2.0]

Previous release; no changelog was kept before 0.3.0.
