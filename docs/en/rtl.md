# Mix Persian and English on a page

[فارسی](../fa/rtl.md) · [English guide](README.md)

## Why text moves around

Persian runs right to left. English and most code run left to right. When a
sentence mixes directions, punctuation and numbers can appear to jump across
a word or a link. Mark the direction of the smallest phrase that needs it.
Keep punctuation that belongs to the surrounding sentence outside that span.

## Mark a phrase in the other direction

In a Persian paragraph, wrap an English phrase in a left-to-right span.
In an English paragraph, do the reverse. The `dir` attribute sets the
direction; `lang` identifies the language.

```html
<p dir="rtl" lang="fa">از <span dir="ltr" lang="en">Quick Start</span> شروع کنید.</p>
<p dir="ltr" lang="en">See <span dir="rtl" lang="fa">راهنمای شروع</span> for setup.</p>
```

In a Markdown paragraph whose direction is already set by the page, paste
just the inner `<span>`. Use these examples where inline HTML is supported.

## Keep URLs, code, and shortcuts readable

Mark a whole URL, path, or shortcut left to right rather than wrapping each
piece. If a URL is also the link label, put the direction on the link
itself. Markdown backtick code spans cannot take a `dir` attribute; use
`<code dir="ltr">` for code that needs an explicit direction.

Fenced code blocks are already left to right when syntax highlighting is on
(the default). If highlighting is off (`markdown.highlight.enabled: false`)
and a shell block follows the page direction, use the
`<pre dir="ltr"><code>` form below instead of a Markdown fence.

```html
<p dir="rtl" lang="fa">
  مستندات: <a dir="ltr" href="https://example.com/docs/v2">https://example.com/docs/v2</a>؛
  مسیر <code dir="ltr">docs/rtl.md</code> و میان‌بر <kbd dir="ltr">Ctrl+Shift+P</kbd>.
</p>
<pre dir="ltr"><code>wg build
wg check</code></pre>
```

Keep the direction of a number with its unit or product name when they
belong together, for example `<span dir="ltr" lang="en">Python 3.12</span>`.

## Page direction and themes

The generator sets document-level `lang` and `dir` from `site.language` and
`site.direction`. See [Running in Iran](iran.md) for Persian site defaults.
Inline markup changes a phrase, not the page setting or digit format.

When authoring a theme, prefer CSS logical properties such as
`margin-inline-start` over `margin-left` where the layout should flip.
For more examples see the [W3C guide to inline direction](https://www.w3.org/International/articles/inline-bidi-markup/).
