# Theme gallery

[فارسی](../fa/themes.md) · [English guide](README.md)

## Bundled themes

`pip install website-generator` installs the `wg-themes` package with
five themes: `minimal-blog`, `editorial-ledger`, `midnight-zine`,
`sunlit-notes` and `docs-basic`. You do not need to copy a theme into your
project to use one. To switch, change `theme.name` in `config.yaml` and
rebuild:

```yaml
theme:
  name: editorial-ledger
```

```bash
wg build
wg serve
```

A theme you put in `themes/<name>/` in your project wins over a bundled
theme with the same name. The example site
[artart.dev](https://artart.dev), a portfolio and blog, is built with
`minimal-blog`; its sources are in
[examples/artart-dev](../../examples/artart-dev/README.md).

## Compare the themes

| Theme | Look | Good for |
| --- | --- | --- |
| `minimal-blog` | Dark charcoal background, warm orange accent, serif headings | Personal blogs and portfolios |
| `editorial-ledger` | Warm paper tones, brick-red accent, serif text, newspaper-style masthead | Essays, long reads and archives |
| `midnight-zine` | Dark navy background with pink and cyan glows, heavy display headings | Magazine-style posts, launch notes and product updates |
| `sunlit-notes` | Cream background with ruled notebook lines, rust accent, serif headings | Personal notes, journals and build logs |
| `docs-basic` | Light blue background with a faint grid, blue accent, sidebar beside each page | Developer blogs, changelogs and documentation-style posts |

The colours above are the ones in each theme's `theme.yaml`. A project
created with `wg init` uses them as they are; see
[Customizing colours and fonts](#customizing-colours-and-fonts) to change
them.

## minimal-blog

A calm dark theme. The background is charcoal (`#1e2127`), cards are a
lighter grey (`#282c34`) with rounded corners and a soft shadow, and links
and accents use a warm orange (`#d19a66`). Body text uses
`'Segoe UI', sans-serif` and headings use `'Georgia', serif`. The header
is a simple bar with the site name, the navigation and the search box, and
it stays at the top and blurs the content behind it when the page
scrolls. Pages are a single column with a small label above the title. It is the only bundled theme
with its own block, `minimal-blog/spotlight`.

Pick it for a personal blog or portfolio that should stay out of the way of
the content. It also has a second preset, `contrast`, with a darker navy
background, near-white text and a green accent (`#22c55e`).

```yaml
# config.yaml
theme:
  name: minimal-blog
```

```yaml
# theme.settings.yaml
preset: contrast
tokens:
  colors:
    accent: "#d19a66"
```

## editorial-ledger

A theme styled like a small digital newspaper. The background is warm
paper (`#efe5d6`) with a light gradient at the top, cards are cream
(`#fffaf1`) with almost square corners, and the accent is brick red
(`#8f3b2e`). Text is set in serif fonts: `'Palatino Linotype', 'Book Antiqua', serif`
for the body at 18px and `'Baskerville Old Face', 'Times New Roman', serif`
for headings. The header is a masthead with a tagline, an edition line and
numbered navigation links. On collection pages a side column introduces the
archive, and on posts a sidebar shows the date, the reading time and a
short summary.

Pick it for essays, long-form writing and archives. Its second preset,
`weekend`, uses a lighter paper background and a teal accent (`#305f72`).

```yaml
# config.yaml
theme:
  name: editorial-ledger
```

```yaml
# theme.settings.yaml
preset: weekend
tokens:
  colors:
    accent: "#8f3b2e"
```

## midnight-zine

A dark, magazine-like theme. The background is deep navy (`#090d16`) with
soft pink and cyan glows at the top, cards are dark blue (`#10182a`) with
very rounded corners, and the accent is bright pink (`#ff5da2`). Body text
uses `'Franklin Gothic Book', 'Arial Narrow', sans-serif` and headings use
heavy `'Impact', 'Arial Black', sans-serif`. A thin strip above the header
shows a "Live" badge and a tagline, and the header shows an issue line.
Collection pages put an introduction beside the list of posts, and posts
open with a large hero header and have a sidebar with notes.

Pick it for a bold, magazine-style site: launch notes, release posts,
experiments or essays. Its second preset, `dawn`, keeps the dark
background and changes the accent to cyan (`#58e1ff`).

```yaml
# config.yaml
theme:
  name: midnight-zine
```

```yaml
# theme.settings.yaml
preset: dawn
tokens:
  colors:
    accent: "#ff5da2"
```

## sunlit-notes

A light theme that looks like a notebook. The background is cream
(`#f7f1e1`) with faint ruled lines and a margin line, cards are off-white
(`#fffdf7`) with rounded corners, and the accent is rust (`#af502e`). Body
text uses `'Trebuchet MS', sans-serif` and headings use
`'Palatino Linotype', 'Book Antiqua', serif`. The top of the header has
three decorative tabs ("Journal", "Projects" and "Archive"). Collection
pages have a side column, and posts have a sidebar with the date and
reading time.

Pick it for personal notes, journals, reflections and build logs. Its
second preset, `forest`, changes the accent to green (`#2f6e5f`).

```yaml
# config.yaml
theme:
  name: sunlit-notes
```

```yaml
# theme.settings.yaml
preset: forest
tokens:
  colors:
    accent: "#af502e"
```

## docs-basic

A light, technical theme that looks like a field manual. The background is
pale blue (`#eef3fb`) with a faint grid, cards are near-white (`#fbfdff`),
and the accent is blue (`#0f5bd5`). Body text uses
`'Trebuchet MS', sans-serif` and headings use
`'Bahnschrift', 'Arial Narrow', sans-serif`. A status bar above the header
shows a "Stable build" badge and a tagline, the site name has a short
subtitle under it, and the navigation links are numbered. Pages have a
sidebar beside the content with the page type, the date and the reading time.

Pick it for developer blogs, changelogs, implementation notes and
documentation-style posts. It defines only the `default` preset.

```yaml
# config.yaml
theme:
  name: docs-basic
```

```yaml
# theme.settings.yaml
preset: default
tokens:
  colors:
    accent: "#0f5bd5"
```

## Customizing colours and fonts

`theme.settings.yaml` chooses a preset with `preset` and overrides design
tokens under `tokens`. Project tokens win over the theme's own tokens and
the preset's tokens.

```yaml
preset: default
tokens:
  colors:
    accent: "#0f766e"
  typography:
    body-family: "'Segoe UI', sans-serif"
    heading-family: "'Georgia', serif"
```

The `theme.settings.yaml` that `wg init` creates sets no tokens and no
component variants; it only contains `preset: default` and commented-out
examples. So when you change `theme.name` in `config.yaml`, the new
theme appears with its own colours, fonts and layout right away. Add a
`tokens` block only when you want to override something on purpose.

Each theme also picks code highlighting colours that suit its palette; see
[Configuration](configuration.md) to change them.

## Styling the search filters

When the built site has tags, categories, Jalali dates or product prices,
the search box shows filter controls: drop-down lists
(`.wg-search__select`), minimum and maximum price fields
(`.wg-search__price`), their labels (`.wg-search__filter-label`) and a small
details line under each result (`.wg-search__meta`). By default they use the
theme's text colour through `currentColor` and `inherit`, which suits all
five bundled themes, including the dark `midnight-zine`. The open drop-down
list uses the page's colour scheme, so its options stay readable on dark
backgrounds.

The search stylesheet is the last stylesheet on the page, so rules in
`site-theme/styles/overrides.css` cannot simply come after it. Instead, set
the custom properties it reads. Put them on `.wg-search` in
`site-theme/styles/overrides.css`:

```css
/* site-theme/styles/overrides.css */
.wg-search {
  --wg-search-filter-surface: #10182a;
  --wg-search-filter-color: #f6f6f2;
  --wg-search-filter-border: #28324a;
  --wg-search-filter-label-color: #96a3bc;
  --wg-search-filter-focus: #ff5da2;
  --wg-search-filter-radius: 0.5rem;
  --wg-search-filter-gap: 0.75rem;
  --wg-search-meta-color: #96a3bc;
}

.wg-search__filters {
  margin-block-start: 0.75rem;
  padding-inline: 0;
}

.wg-search__select,
.wg-search__price {
  inline-size: 100%;
  max-inline-size: 14rem;
}
```

| Custom property | Default | What it colours |
|---|---|---|
| `--wg-search-filter-surface` | `transparent` (options: `Canvas`) | Background of the lists and price fields |
| `--wg-search-filter-color` | `inherit` (options: `CanvasText`) | Text in the lists and price fields |
| `--wg-search-filter-border` | `currentColor` | Border of the lists and price fields |
| `--wg-search-filter-label-color` | `inherit` | Filter labels |
| `--wg-search-filter-focus` | `currentColor` | Keyboard focus outline |
| `--wg-search-filter-radius` | `0.375rem` | Corner radius |
| `--wg-search-filter-gap` | `0.5rem` | Space between filters |
| `--wg-search-meta-color` | `inherit` | Details line under each result |

Use logical properties such as `inline-size`, `margin-block`,
`margin-inline` and `padding-inline` so the same rules work on Persian RTL
pages and English LTR pages. If you change the focus outline, keep a visible
`:focus-visible` style, and check the contrast of text and borders in both
light and dark themes.

## Writing your own theme

To change one template of a bundled theme, copy it into `site-theme/` with
`wg theme eject`. To build a theme from scratch or package themes for
others, read the [theme author guide](../developer/THEME_AUTHOR_GUIDE.md).
