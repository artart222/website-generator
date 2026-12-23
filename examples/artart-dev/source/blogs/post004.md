---
title: Bilingual defaults, path safety, and shared alt-text checks in Website Generator
slug: bilingual-ssg-path-safety-alt-checks
summary: How Website Generator keeps Persian and English in parity, rejects escaping config paths, shares one alt-text rule between build warnings and wg check, and hardens ZWNJ-aware search.
authors:
  - Artin Mobasher
date: 2026-12-23
description: "A look inside Website Generator's Persian and RTL defaults, the merged config path guard from PR #21, the shared alt-text check from PR #15, and hardened ZWNJ-aware Persian search."
type: blog
layout: document
tags:
  - static-site-generators
  - python
  - rtl
  - accessibility
  - security
---

# Bilingual defaults, path safety, and shared alt-text checks in Website Generator

Earlier this month I wrote about [how Website Generator evolved](/blog/building-website-generator/) and [why I added `wg check`](/blog/built-in-link-checks/) to catch broken links before a push deploys this site. Since then, several first-time contributors picked up `good first issue` tasks and helped tighten the edges: rejecting traversal and absolute paths in config, warning about missing `alt` text during Markdown builds, documenting and improving Persian search, and adding a mixed RTL/LTR writing guide.

This post walks through what landed on `main`, why each safeguard is shaped the way it is, and what changed during review.

## What "bilingual" means here

"Bilingual" can mean two different things in a static site generator:

1. **A site written in Persian or in English.** Each site has one `site.language`, and the generator adapts the output to it. Setting `site.language: fa` (or running `wg init --language fa`) gives `<html lang="fa" dir="rtl">` across every bundled theme.
2. **A project documented in both languages.** The user guides live in `docs/en/` and `docs/fa/`, with the same chapters in the same order. Reference files carry a Persian twin next to them (`NAME.fa.md`). `tests/test_docs_parity.py` fails if one side gains a chapter, section, or code example that the other lacks.

That parity test is what keeps both editions honest as features land—including the mixed Persian/English writing guide contributed by [@suirindo](https://github.com/suirindo) in [PR #23](https://github.com/artart222/website-generator/pull/23).

## RTL done right: one language setting, sensible defaults

The language configuration lives under `site` in `config.yaml`:

```yaml
site:
  language: fa
  direction: auto         # auto | rtl | ltr
  locale: auto            # auto | fa-IR | en-US ...
  digits: auto            # auto | persian | latin
  calendar: auto          # auto | jalali | gregorian
  currency_display: auto  # auto | rial | toman | code
```

Every key except `language` defaults to `auto`, so `site.language: fa` is enough to get `direction: rtl` (via `RTL_LANGUAGES`), Persian digits, the Jalali calendar, and prices displayed in rial. You can override any individual choice—for example, `site.currency_display: toman` is an explicit opt-in, and `site.digits: latin` keeps Latin digits on a Persian site.

A few small details carry most of the weight:

- **Jalali dates with Persian month names.** Pure-Python arithmetic conversion lives in `packages/wg-contracts/wg_contracts/l10n.py` (re-exported by `core.l10n`) with no extra dependency. Placing it in `wg-contracts` ensures the generator, the order runtime, and Studio format dates, digits, and rial identically.
- **Numbers and money.** Persian output uses Persian digits and the Persian thousands separator (`٬`), so a price renders as `۳٬۲۹۰٬۰۰۰ ریال`.
- **Readable Unicode slugs.** `make_slug()` in `auto` mode keeps non-Latin text readable (`سلام دنیا` becomes `سلام-دنیا`) while folding Arabic `ي`/`ك` to Persian `ی`/`ک`, stripping zero-width non-joiners, and converting Persian digits to Latin. It also sanitizes traversal input: `../../etc/passwd` becomes `etc-passwd`. `content.slug_style: ascii` restores ASCII-only slugs when you want them.
- **Offline-friendly defaults.** Vazirmatn is bundled, nothing loads from Google Fonts or a foreign CDN, and building a site requires no Node.js or npm. Django templates are the default; Jinja2 is opt-in via `build.template_engine: jinja`.

## Path safety: rejecting `..` and absolute paths in config

Issue [#19](https://github.com/artart222/website-generator/issues/19) asked for a config guard along the lines of Hugo v0.171.1: paths in config should not be able to read or write outside the project.

Most paths were already safe. Slugs and route prefixes run through `make_slug()`, and the build output directory itself is guarded by `packages/wg-core/core/output_guard.py`, which refuses the filesystem root, your home directory, the project root, or any configured input—and requires `--force` for an output folder outside the project.

Two settings bypassed that guard:

- `content.collections.<name>.index.output_path`, handled in `build_output_path()` (`core/routing.py`), was joined directly onto the output directory.
- `source.path` for JSON content sources, read in `read_json()` (`core/content_sources.py`), was opened as given.

[@rithik2812](https://github.com/rithik2812) picked up #19 and sent [PR #21](https://github.com/artart222/website-generator/pull/21). It adds one shared helper, `resolve_safe_relative_path()`, in `packages/wg-core/core/output_guard.py`:

```python
def resolve_safe_relative_path(
    base: Path,
    value: str,
    *,
    label: str = "path",
) -> Path:
    """Resolve a relative path inside base."""
    raw = str(value).strip()
    if not raw:
        raise UnsafeOutputDirectoryError(
            f"{label} must not be empty."
        )

    windows_path = PureWindowsPath(raw)
    normalized = raw.replace("\\", "/")
    if (
        Path(normalized).is_absolute()
        or windows_path.is_absolute()
        or windows_path.drive
        or windows_path.root
        or any(p == ".." for p in normalized.split("/"))
    ):
        raise UnsafeOutputDirectoryError(
            f"{label} must be a safe relative path: {value!r}"
        )

    base_path = base.resolve()
    candidate = (base_path / normalized).resolve()
    if not candidate.is_relative_to(base_path):
        raise UnsafeOutputDirectoryError(
            f"{label} must stay inside {base_path}: {value!r}"
        )
    return candidate
```

Three properties make it sturdy:

- **Cross-platform Windows checks.** Checking `PureWindowsPath` rejects drive paths (`C:\Windows\x` and even `C:foo`) and UNC paths (`\\server\share\x`) on Linux as well as Windows.
- **Strict segment rejection.** Any `..` segment is rejected outright, and for `source.path` every absolute path is rejected—even one pointing inside the project. `--force` only applies to `build.output_directory`.
- **Symlink awareness.** Resolving `candidate` and verifying `is_relative_to(base_path)` catches symlinks inside the base folder that point outside it.

During review before merging PR #21, I tightened one more detail in `routing.py`: `build_output_path()` now derives its return path from `safe_candidate` (the checked, trimmed, normalized path) relative to the resolved `output_dir`, so surrounding whitespace like `"  blog/all.html  "` is no longer kept. Call-site tests for `index.output_path`, real-build tests confirming `../evil.html` writes nothing outside the site, and matching EN/FA user-guide notes landed together.

## Alt-text checks: one rule at build time and after the build

`wg check` already scans the **built** HTML for broken links, broken anchors, missing images, and images missing an `alt` attribute. Issue [#13](https://github.com/artart222/website-generator/issues/13) asked for an earlier heads-up during Markdown conversion so authors spot the gap as they write.

[@maoji-y](https://github.com/maoji-y) implemented this in [PR #15](https://github.com/artart222/website-generator/pull/15) with `_ImageAltChecker` (an `HTMLParser` subclass) and `process_source_content()` in `packages/wg-core/processor/markdown_processor.py`. Both `core/page.py` and `core/discovery.py` call it, covering serial builds, parallel workers, and Markdown content-source collections while ignoring image examples inside fenced code blocks.

During review, we extracted the predicate into a single shared helper in `packages/wg-core/core/accessibility.py`:

```python
DECORATIVE_ROLES = frozenset({"presentation", "none"})

def image_needs_alt_warning(attrs):
    has_alt = False
    role = ""
    for name, value in attrs:
        lowered = name.lower()
        if lowered == "alt":
            has_alt = True
        elif lowered == "role":
            role = (value or "").strip().lower()
    return not has_alt and role not in DECORATIVE_ROLES
```

Both `_ImageAltChecker` and `wg check` (`core/linkcheck.py`) now call `image_needs_alt_warning()`, so they can never disagree:

- A missing `alt` attribute warns.
- `alt=""` marks an image as intentionally decorative and stays quiet.
- `role="presentation"` and `role="none"` stay quiet too.
- Because Markdown image syntax always emits an `alt` attribute, the build warning catches raw `<img>` tags that omit `alt`.

The build warning includes the source file and line number from `HTMLParser.getpos()`:

```text
source/page.md:4: image 'photo.jpg' has no alt attribute
```

`wg build` still exits 0 so authors aren't blocked while drafting, while `wg check --no-build --strict` fails the deploy of this site before anything is copied to the server.

## Persian search kept getting better

Client-side search runs in the browser with no backend, folding Arabic and Persian letter forms (`ك`/`ک`, `ي`/`ی`), diacritics, zero-width non-joiners (ZWNJ), and Persian/Arabic digits across matching Python and JavaScript rules.

[@dheerajc8073](https://github.com/dheerajc8073) contributed two rounds of improvements:

- [PR #26](https://github.com/artart222/website-generator/pull/26) documented the shared Python and JavaScript normalization rules in both `docs/en/configuration.md` and `docs/fa/configuration.md`.
- [PR #34](https://github.com/artart222/website-generator/pull/34) made joined Persian queries match ZWNJ and spaced forms (including standalone `به` → `ب`).

After #34 merged, one subtle edge case remained: stripping spaces across an entire string let short queries like `نام` match across two words like `این امروز`. On `main` now, compact matching runs only as a fallback and anchors matches to Persian word starts—blocking cross-word false positives while keeping joined/ZWNJ matches (`می‌روم`/`میروم`, `کتاب‌خانه`/`کتابخانه`) and words ending in `به` (`تجربه`, `کعبه`) intact.

Alongside search hardening, recent commits on `main` also added client-side faceted search filters (tags, categories, Jalali dates, and Rial prices), optional `llms.txt` / `llms-full.txt` generation with `wg check` validation, product guardrails in `wg check` for published items missing an image, SKU, or valid price, and `wg backup` for portable secret-free `.tar.gz` archives.

## What outside contributors taught me

Every merged community PR reinforced three habits:

- **Small, scoped issues with file pointers work.** Naming the exact modules, functions, and tests lets a first-time contributor jump straight in without reading the whole monorepo.
- **One shared helper beats two copies.** One path guard serves both config settings, and one `image_needs_alt_warning()` rule serves both `wg build` and `wg check`.
- **Bilingual docs belong in "done".** User-facing changes update English and Persian docs together, and `tests/test_docs_parity.py` keeps them aligned.

## Try it

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate
python scripts/install_editable.py

wg init my-site --starter blog --language fa
cd my-site
wg build
wg check
```

The repository is MIT-licensed: [github.com/artart222/website-generator](https://github.com/artart222/website-generator), with documentation in [English](https://github.com/artart222/website-generator/tree/main/docs/en) and [فارسی](https://github.com/artart222/website-generator/tree/main/docs/fa).

Thanks again to [@rithik2812](https://github.com/rithik2812), [@maoji-y](https://github.com/maoji-y), [@dheerajc8073](https://github.com/dheerajc8073), and [@suirindo](https://github.com/suirindo) for the contributions.
