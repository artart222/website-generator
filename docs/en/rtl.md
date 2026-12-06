# Mixed-direction text (RTL and LTR on one page)

[فارسی](../fa/rtl.md) · [All languages](../index.md)

Persian sites are right-to-left and English sites are left-to-right, and the
generator sets that up for the whole document. This chapter is about the text
*inside* a page: a Latin product name in a Persian article, a Persian shop name
on an English page, a URL, a code sample or a number next to one.

## Why mixed-direction text breaks

A paragraph has one direction and everything in it is laid out from that side.
A stretch of the opposite direction keeps its own characters in order, but the
neutral characters around it — a comma, a full stop, a colon, a bracket — and
runs of digits are placed by the direction of the paragraph, not by the words
you typed next to them. The damage is usually one of these:

- a comma or full stop that belongs at the end of a Latin name jumps to the
  start of the line;
- `file.txt` or `v2.4` comes apart and the dot looks misplaced;
- a URL followed by a Persian full stop is broken across two visual lines;
- an English phrase in brackets puts the closing bracket on the wrong side.

The characters in the file are correct; only the visual order is wrong. That is
why an editor looks fine and the published page does not.

## What the generator already does

- `site.language: fa` gives the site `<html lang="fa" dir="rtl">`, Jalali
  dates, Persian digits and rial prices; `en` gives the left-to-right
  equivalents. See [Running in Iran](iran.md#persian-content) and
  [Configuration](configuration.md).
- `site.direction` is `auto` by default and resolves to `rtl` for `fa` and
  `ltr` for `en`. Set it to `rtl` or `ltr` to override that choice.
- Every bundled theme prints
  `<html lang="{{ site_language }}" dir="{{ site_direction }}">`, so the
  document direction is never something you repeat on each page.

None of this can guess the direction of one phrase inside a sentence. That is
what the markup below is for.

## Mark a span in the other direction

Wrap the phrase in an element with `dir` and `lang`. `dir` does the layout;
`lang` tells the browser and screen readers which language to read,
spell-check and hyphenate.

```html
<p dir="rtl" lang="fa">
  این نسخه با <span dir="ltr" lang="en">Acme Cloud</span> کار می‌کند.
</p>

<p dir="ltr" lang="en">
  The Persian name <span dir="rtl" lang="fa">فروشگاه من</span> is on the card.
</p>
```

Markdown passes raw HTML through, so the same span works in a post, and the
line you would otherwise have to reorder stays readable:

```markdown
این نسخه با <span dir="ltr" lang="en">Acme Cloud</span> کار می‌کند و قیمتش
۳٬۲۹۰٬۰۰۰ ریال است.
```

For a value with no spaces in it — a version, a file name, a product code —
`<bdi>` is enough and needs no `dir` attribute.

## Code, links and keyboard shortcuts

An inline code span is a single run of Latin text and a fenced block is laid
out as a block of its own, so both keep their order. What still goes wrong is
the sentence around them.

```markdown
نصب با `pip install wg-cli` انجام می‌شود.

- نشانی: <https://artart.dev/docs>
- مسیر: `C:\Users\you\site`
- میان‌بر: <kbd>Ctrl</kbd> + <kbd>S</kbd>
```

Rules of thumb:

- keep a code span on one line and let the paragraph wrap around it;
- put a URL on its own line, or wrap it as
  `<span dir="ltr" lang="en">https://artart.dev/docs</span>` when it has to sit
  inside a Persian sentence;
- keyboard shortcuts read better as separate `<kbd>` elements than as one
  string such as `Ctrl+S`.

## Numbers

A number takes the direction of the text around it, which is what you want most
of the time. It goes wrong when a Latin identifier and a number sit next to
each other, so isolate the identifier.

```html
<p dir="rtl" lang="fa">
  نسخهٔ <bdi>v2.4.1</bdi> در تاریخ 2026-12-03 منتشر شد؛ ۱٬۲۰۰ نسخه دانلود شد.
</p>

<p dir="ltr" lang="en">
  Persian digits such as ۱٬۲۰۰ are fine in English text; wrap a Persian date
  phrase in <span dir="rtl" lang="fa">۱۲ آذر</span> to keep it together.
</p>
```

`site.digits: auto` already writes Persian digits on a Persian site, so do not
convert them by hand unless you want the other form on purpose.

## For theme authors

- Keep using `site_direction` (and `site_language`) in `layouts/base.html`
  instead of hard-coding `dir="rtl"`;
- keep using CSS logical properties (`padding-inline-start`,
  `border-inline-start`, `inset-inline-end`, `text-align: end`,
  `float: inline-start`) rather than `left` and `right`, so the same
  stylesheet serves both directions;
- if a component must stay left-to-right — a code block, a chart axis — set
  `dir="ltr"` on that component and not on the page;
- the rest of the contract is in the
  [Theme author guide](../developer/THEME_AUTHOR_GUIDE.md), under "Language,
  direction and localized values".
