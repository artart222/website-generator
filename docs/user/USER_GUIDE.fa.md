# راهنمای کاربر

[English](USER_GUIDE.md)

این راهنما برای کسانی است که با تولیدکننده سایت می‌سازند. تمرکز آن بر روند کار کنونی، قالب کنونی پیکربندی و سامانهٔ کنونی پوسته‌هاست.

## چه چیزی به دست می‌آورید

1. یک وب‌سایت استاتیک که در `output/` ساخته می‌شود
2. محتوای Markdown با front matter به زبان YAML
3. مسیریابی بر پایهٔ مجموعه (collection) برای صفحه‌هایی مثل وبلاگ، مستندات یا کالاهای فروشگاه
4. بسته‌های پوسته با امکان جایگزینی در سطح پروژه
5. خروجی JSON و ساخت Tailwind (اختیاری)، به‌همراه جزیره‌های frontend برای بخش‌های تعاملی

## مستندات

راهنماهای همراه در `docs/` را برای نویسندگان افزونه، نویسندگان پوسته، یکپارچگی با runtime، برنامه‌ریزی مهاجرت و آمادگی انتشار ببینید. راهنمای گام‌به‌گام کاربر به فارسی در [docs/fa](../fa/README.md) است.

## پیش‌نیازها

1. پایتون 3.12 یا بالاتر
2. نصب پروژه (monorepo؛ همهٔ بسته‌های workspace را به‌صورت editable نصب می‌کند):

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python scripts/install_editable.py
```

این دستور `wg-contracts`، `wg-themes`، `wg-core`، `wg-commerce`، `wg-runtime`، `wg-studio` و خط فرمان `website-generator` در ریشه را نصب می‌کند. تا این بسته‌ها نصب نشده باشند `pip install -e .` به‌تنهایی کار نمی‌کند؛ آن‌ها در PyPI منتشر نشده‌اند.

3. اختیاری برای ساخت Tailwind:
   نسخهٔ مستقل خط فرمان Tailwind (بدون نیاز به Node.js)، یا Node.js و npm

اگر نمی‌خواهید نقطهٔ ورود خط فرمان را نصب کنید، می‌توانید همین دستورها را با `python cli.py ...` اجرا کنید.

## شروع سریع

سایت نمونه‌ای را که در همین مخزن هست بسازید:

```bash
wg build
wg serve --build-first
```

باز کنید:

```text
http://127.0.0.1:8000/
```

ساخت خودکار هنگام ویرایش:

```bash
wg watch
```

## شروع یک سایت تازه

یک اسکلت پروژهٔ تازه بسازید:

```bash
wg init my-site
cd my-site
wg build
wg serve --build-first
```

این اسکلت این‌ها را می‌سازد:

1. `config.yaml`
2. `theme.settings.yaml`
3. `source/index.md`
4. `source/blogs/hello-world.md`
5. `site-theme/`

## روند کار با خط فرمان

ساخت سایت:

```bash
wg build
```

سرو کردن خروجی ساخته‌شده:

```bash
wg serve --build-first
```

پاییدن تغییرات محتوا، فایل‌های پوسته و پیکربندی:

```bash
wg watch
```

بررسی سایت ساخته‌شده برای پیوندهای شکسته، تصویرهای گم‌شده و تصویرهای بدون متن
جایگزین (اول می‌سازد؛ `--no-build` خروجی موجود را بررسی می‌کند، `--strict`
هشدارها را هم ناموفق می‌شمارد و `--json` گزارش ماشین‌خوان چاپ می‌کند):

```bash
wg check
```

اجرای همراه runtime جنگو:

```bash
wg runtime django
```

## ساختن فایل‌های محتوا

فایل محتوا بسازید:

```bash
wg new page "About"
wg new post "Release Notes"
wg new post "Version 1.0" --slug version-1-0
```

ابزارهای پوسته:

```bash
wg theme inspect
wg theme create my-theme
wg theme eject partials/header.html
```

## فایل‌های محتوا

محتوا معمولاً به‌صورت Markdown با front matter به زبان YAML نوشته می‌شود.

برای تصویرهای معنادار متن جایگزین توصیفی بنویسید، مثلاً
`![Wind speed across the site](wind-map.png)`. هنگام تبدیل Markdown،
`wg build` برای هر تگ `<img>` در HTML خام که ویژگی `alt` ندارد هشدار
می‌دهد و مسیر فایل منبع، شمارهٔ خط در HTML تبدیل‌شده و نشانی تصویر را
گزارش می‌کند. این هشدار فرایند ساخت را متوقف نمی‌کند و `wg check` همین
قاعده را روی سایت ساخته‌شده به کار می‌برد. `alt=""` خالی یعنی تصویر عمداً
تزئینی است، پس هشداری نمی‌گیرد؛ `role="presentation"` و `role="none"` هم
همین‌طور. دستور تصویر در Markdown همیشه ویژگی `alt` می‌سازد
(`![](divider.svg)` به `alt=""` تبدیل می‌شود)، پس `alt=""` را فقط برای
تصویرهایی به کار ببرید که واقعاً تزئینی هستند.

نمونهٔ صفحه:

```md
---
title: My First Post
summary: Intro post
date: 2026-03-22
type: blog
layout: document
tags:
  - python
  - static-sites
blocks:
  - type: hero
    content:
      title: Welcome
      text: This section is rendered before the Markdown body.
---

# Hello world

This is my first post.
```

فیلدهای مفید front matter:

1. `title`
2. `slug`
3. `summary`
4. `description`
5. `date` (یک تاریخ تقویمی `2026-12-03`، یا تاریخ و زمان با ثانیه مانند `2026-12-03 14:05:30` یا ISO 8601 `2026-12-03T14:05:30+03:30`)
6. `type`
7. `layout`
8. `draft`
9. `tags`
10. `blocks`

نکته‌ها:

1. `draft: true` صفحه را در ساخت نادیده می‌گیرد
2. اگر `type` نباشد، پیش‌فرض مجموعه به کار می‌رود
3. اگر `slug` نباشد، از روی عنوان ساخته می‌شود
4. `layout` معمولاً به یک چیدمان پوسته مانند `document` یا `collection` اشاره می‌کند
5. `date` می‌تواند ساعت هم داشته باشد (`2026-12-03 14:05:30` یا ISO 8601 با منطقهٔ زمانی). مقدارهای فقط تاریخ، آغاز همان روز حساب می‌شوند. فهرست‌ها، خوراک‌ها و نقشهٔ سایت از همین تاریخ و زمان استفاده می‌کنند؛ دو نوشته با ثانیهٔ یکسان بر پایهٔ عنوان و سپس مسیر فایل مرتب می‌شوند.

## مجموعه‌ها

مجموعه‌ها به تولیدکننده می‌گویند محتوا کجاست و چطور مسیریابی شود.

نمونه:

```yaml
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route:
        prefix: blog
      layout: document
      index:
        enabled: true
        layout: collection
        output_path: blog/index.html
        title: Blog
    pages:
      path: ./source
      type: page
      route:
        prefix: ""
      layout: document
```

با این پیکربندی:

1. نوشته‌های وبلاگ در `output/blog/<slug>/index.html` ساخته می‌شوند
2. صفحهٔ اصلی وبلاگ در `output/blog/index.html` ساخته می‌شود
3. صفحه‌ای با `type: index` صفحهٔ اصلی سایت در `output/index.html` می‌شود

## ساخت افزایشی

با `build.incremental: true` پوشهٔ خروجی بین ساخت‌ها نگه داشته می‌شود و
فقط آنچه تغییر کرده دوباره رندر می‌شود. ساخت فهرست خود را در
`output/.wg-build-cache.json` نگه می‌دارد.

- ویرایش متن یک صفحه فقط همان صفحه را دوباره رندر می‌کند.
- افزودن، حذف یا تغییر نام یک صفحه، یا تغییر عنوان، تاریخ، خلاصه، برچسب
  یا دسته، همهٔ صفحه‌ها را دوباره رندر می‌کند (ناوبری و فهرست‌ها ممکن است
  آن را نشان دهند).
- تغییر `config.yaml`، تنظیمات پوسته، هر قالب، partial یا بلوک، یک
  کاتالوگ ترجمه (`locales/`)، یک فایل داده یا ارتقای wg همه چیز را دوباره
  رندر می‌کند.
- صفحه‌ها و فایل‌های JSON در `data/` که دیگر ساخته نمی‌شوند (نوشتهٔ
  حذف‌شده، slug تغییرکرده) از پوشهٔ خروجی پاک می‌شوند و پوشه‌های خالی هم
  حذف می‌شوند. هیچ چیز بیرون از پوشهٔ خروجی دست نمی‌خورد.

فایل‌های ایستا در هر ساخت کپی می‌شوند؛ فایل ایستای حذف‌شده تا ساخت کامل
بعدی (`build.incremental: false`) در پوشهٔ خروجی می‌ماند.

## صفحه‌بندی، برچسب‌ها، دسته‌ها و خوراک‌ها

- **صفحه‌بندی.** صفحهٔ فهرست هر مجموعه ۱۰ مورد در هر صفحه نشان می‌دهد:
  `/blog/`، `/blog/page/2/`، ... آن را با `index.per_page` در مجموعه تغییر
  دهید (`0` صفحه‌بندی را خاموش می‌کند). موارد از تازه‌ترین مرتب می‌شوند؛
  حتی در یک روز تقویمی، موردی که ساعت دیرتری دارد زودتر می‌آید. مقدارهای
  فقط تاریخ، آغاز همان روز حساب می‌شوند. فقط وقتی تاریخ و زمان دقیقاً
  یکسان است، عنوان (و سپس مسیر فایل) تصمیم می‌گیرد، پس ترتیب روی هر
  رایانه‌ای یکی است.
- **برچسب‌ها و دسته‌ها.** با `TaxonomyPlugin` در `plugins`، هر مقدار
  `tags:` و `categories:` (یا `category:`) در front matter صفحه‌ای با فهرست
  نوشته‌هایش می‌گیرد (`/tags/python/`، `/tags/طراحی/`، `/categories/notes/`)
  و نمای کلی در `/tags/` و `/categories/` هست. نوشته‌ها به برچسب‌ها و
  دسته‌هایشان پیوند می‌دهند. تنظیمات:

  ```yaml
  taxonomies:
    tags: {enabled: true, route: tags, per_page: 10}
    categories: {enabled: true, route: categories, per_page: 10}
  ```

- **RSS و Atom.** با `FeedPlugin` در `plugins`، ساخت فایل‌های
  `feed.xml` (RSS 2.0) و `atom.xml` (Atom) را با ۲۰ نوشتهٔ تاریخ‌دار تازه‌تر
  از هر مجموعه با `type: blog` می‌نویسد و هر صفحه در `<head>` به آن‌ها پیوند
  می‌دهد تا خوراک‌خوان‌ها پیدایشان کنند. تاریخ‌های خوراک از نوشته‌ها می‌آیند،
  پس ساخت دوباره همان فایل‌ها را می‌دهد.

  ```yaml
  feeds:
    rss: feed.xml        # "" to skip
    atom: atom.xml       # "" to skip
    limit: 20
    collections: []      # default: collections with type: blog
    full_content: false  # true: whole post instead of the summary
  ```

سایت‌های تازه‌ای که با `wg init` ساخته می‌شوند هر دو پلاگین را فعال دارند.

## پیکربندی

قالب کنونی پیکربندی همان ساختار تودرتوی نسخهٔ ۱ است، ولی `version: 2` پیش‌فرض رسمی پروژه‌های تازه است:

```yaml
version: 2

site:
  name: My Site
  description: Portfolio and blog
  base_url: https://example.com
  base_path: ""          # e.g. /repo for https://user.github.io/repo/
  language: en           # fa for a Persian right-to-left site
  direction: auto        # auto | rtl | ltr
  locale: auto           # auto -> fa-IR for fa, en-US for en
  digits: auto           # auto | persian | latin
  calendar: auto         # auto | jalali | gregorian
  currency_display: auto # auto | rial | toman | code (auto: rial for fa)
  font: auto             # auto (Vazirmatn for fa) | vazirmatn | none
  author: Your Name
  navigation:
    - title: Home
      type: index
    - title: Blog
      collection_index: blog

content:
  source_directory: ./source
  data_dir: ./source/data
  slug_style: auto       # auto | unicode | ascii
  collections: {}

theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
  extra_css_urls: []
  extra_js_urls: []

build:
  output_directory: ./output
  asset_dirs:
    - ./source/assets
  template_engine: django
  log_level: 20

extensions:
  enabled: []   # extension packages and plugin classes, in load order

experimental:
  export_data:
    enabled: false
  tailwind:
    enabled: false
    binary: ""          # path to the standalone tailwindcss executable
    allow_npx: false    # npx may download from npm during the build
```

توصیه‌ها:

1. `site.base_url` را نشانی کامل سایت منتشرشده بگذارید تا نشانی‌های مطلق و نقشهٔ سایت درست باشند
1. `sitemap.xml` همهٔ صفحه‌های منتشرشده را به ترتیب نشانی فهرست می‌کند و `<lastmod>` را از `date` صفحه می‌گیرد (یک تاریخ، یا وقتی صفحه ساعت دارد تاریخ و زمان UTC با ثانیه؛ هرگز روز ساخت، پس ساخت دوباره همان فایل را می‌دهد). برای کنار گذاشتن یک صفحه، مثلاً صفحه‌های تأیید سفارش، `sitemap: false` (یا `noindex: true`) را به front matter آن بیفزایید؛ پیش‌نویس‌ها و صفحهٔ ۴۰۴ هرگز فهرست نمی‌شوند.
1. برای سرو کردن سایت زیر یک زیرمسیر (سایت پروژه در GitHub Pages مانند `https://user.github.io/repo/`)، `site.base_path: /repo` را تنظیم کنید یا مسیر را در `site.base_url` بگذارید (`https://user.github.io/repo`) و `base_path` را خالی بگذارید. آن‌گاه هر نشانی نسبی به ریشه که ساخت می‌نویسد (صفحه‌ها، ناوبری، سبک‌ها، اسکریپت‌ها، تصویرها، پیوندهای نسبی به ریشه در Markdown شما، نقشهٔ سایت) با `/repo` آغاز می‌شود. در قالب‌های پوسته به‌جای نوشتن دستی `/path/` از `{% relative_url "/path/" %}` و `{% absolute_url "/path/" %}` استفاده کنید. `wg serve` سایت را در `http://127.0.0.1:8000/repo/` سرو می‌کند.
1. برای سایت فارسی `site.language: fa` را تنظیم کنید (یا سایت را با `wg init --language fa` آغاز کنید). آن‌گاه هر پوسته `<html lang="fa" dir="rtl">` می‌نویسد، تاریخ‌ها را با تقویم جلالی و رقم‌های فارسی (`۱۲ آذر ۱۴۰۵`) و قیمت‌های `IRR` را به ریال با رقم‌های فارسی (`۳٬۲۹۰٬۰۰۰ ریال`؛ قیمت‌ها به ریال ذخیره می‌مانند) نشان می‌دهد. برای نمایش تومان `site.currency_display: toman` را بگذارید (`۳۲۹٬۰۰۰ تومان`). هر مقدار `auto` دیگر را هم می‌توان تغییر داد، مثلاً `calendar: gregorian` یا `digits: latin`. سبد خرید و قیمت گونه‌ها در مرورگر از همین تنظیمات پیروی می‌کنند.
1. برچسب‌های پوسته (ناوبری، دکمه‌ها، «همین حالا بخرید»، متن ۴۰۴، پیام‌های سبد و پرداخت) از کاتالوگ‌های فارسی و انگلیسی می‌آیند و از `site.language` پیروی می‌کنند. برای تغییر یک برچسب، `locales/fa.json` (یا `en.json`) را کنار `config.yaml` با کلیدهایی که می‌خواهید جایگزین کنید بسازید، مثلاً `{"commerce.buy_now": "همین حالا بخرید"}`، یا آن‌ها را در `config.yaml` زیر `site.translations: {fa: {commerce.buy_now: ...}}` بگذارید. کلیدها در `locales/en.json` هر پوسته و در `packages/wg-core/core/locales/en.json` فهرست شده‌اند.
1. سایت‌های فارسی از فونت وزیرمتن استفاده می‌کنند که از خود سایت سرو می‌شود (`assets/wg/fonts/vazirmatn/`، مجوز SIL Open Font License که فایلش همراه فونت کپی می‌شود). سایت‌های ساخته‌شده هیچ درخواستی به Google Fonts، unpkg، jsDelivr یا CDNهای دیگر نمی‌فرستند و همین آن‌ها را سریع و در شبکه‌های داخل ایران کارا نگه می‌دارد. `site.font: auto` (پیش‌فرض) وزیرمتن را برای فارسی و دیگر زبان‌های با خط عربی فعال می‌کند؛ برای اجبار آن `site.font: vazirmatn` و برای استفاده از فونت‌های پوسته `none` را بگذارید.
1. نشانی صفحه‌ها عنوان‌های فارسی را خوانا نگه می‌دارند: `سلام دنیا` به‌جای آوانویسی مانند `slm-dny` به `/blog/سلام-دنیا/` تبدیل می‌شود. slugهای فارسی نیم‌فاصله را حذف می‌کنند، از ی/ک فارسی و رقم‌های لاتین استفاده می‌کنند. عنوان‌های لاتین slug اسکی خود را نگه می‌دارند (`Café` -> `cafe`). برای نشانی‌های فقط اسکی `content.slug_style: ascii` را بگذارید یا `slug:` را در front matter صفحه تنظیم کنید.
1. مسیرهای نسبی در `config.yaml` نسبت به پوشه‌ای هستند که `config.yaml` در آن است، پس `wg build --config path/to/site/config.yaml` از هر پوشه‌ای کار می‌کند.
2. برای پروژه‌های تازه کلیدهای تودرتوی بالا را ترجیح دهید
3. وقتی سایت بزرگ شد، صفحه‌ها و نوشته‌ها را در مجموعه‌های جدا نگه دارید
4. `build.output_directory` را درون پروژه نگه دارید. ساخت کامل ابتدا آن پوشه را خالی می‌کند، پس ساخت مقدار خالی، ریشهٔ پروژه یا هر پوشهٔ والد آن، پوشهٔ خانهٔ شما، `/` و هر پوشه‌ای را که با یک ورودی (`source`، پوسته‌ها، فایل‌های ایستا، `.git`) هم‌پوشانی دارد رد می‌کند. پوشه‌ای بیرون از پروژه فقط با `wg build --force` پذیرفته می‌شود (همچنین `wg serve --build-first --force` و `wg watch --force`).
5. `content.collections.<name>.index.output_path` و `source.path` یک منبع محتوای بیرونی باید مسیر نسبی باشند. `index.output_path` درون پوشهٔ خروجی و `source.path` درون پروژه حل می‌شود. مقدارهایی که `..` دارند، مسیرهای مطلق و مسیرهای درایو یا UNC ویندوز با خطایی که نام تنظیم را می‌گوید رد می‌شوند. `source.path` مطلق همیشه رد می‌شود، حتی اگر به جایی درون پروژه اشاره کند؛ پس آن را نسبت به پروژه بنویسید. `--force` فقط `build.output_directory` بیرون از پروژه را مجاز می‌کند و اجازه نمی‌دهد `index.output_path` یا `source.path` از پوشهٔ خروجی یا پروژه بیرون بروند.

## ناوبری

ناوبری در `site.navigation` تعریف می‌شود.

نمونه:

```yaml
site:
  navigation:
    - title: Home
      type: index
    - title: Blog
      collection_index: blog
    - title: GitHub
      url: https://github.com/example/repo
```

موارد ناوبری به این ترتیب حل می‌شوند:

1. `url`
2. `collection_index`
3. `type`
4. `collection`

## پوسته‌ها و جایگزینی‌ها

پوسته‌های همراه از بستهٔ نصب‌شدهٔ `wg-themes` می‌آیند؛ پوسته‌های خودتان در
`themes/<theme-name>/` هستند و بر پوستهٔ همراهِ هم‌نام مقدم‌اند.

هر پوسته این‌ها را فراهم می‌کند:

1. چیدمان‌هایی مانند `base`، `document`، `collection` و `not_found`
2. partialهایی مانند سرصفحه و پاصفحه
3. قالب‌های بلوک مانند `hero`، `gallery` یا `faq`
4. توکن‌های پوسته برای رنگ، تایپوگرافی، فاصله‌گذاری و گردی گوشه‌ها
5. CSS پایه و فایل‌های ایستای اختیاری

پوسته را در `config.yaml` انتخاب کنید:

```yaml
theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
```

تنظیمات پوستهٔ ویژهٔ پروژه در `theme.settings.yaml` است:

```yaml
preset: default
presets: {}
tokens:
  colors:
    accent: "#0f766e"
stylesheets: []
scripts: []
```

وقتی می‌خواهید فایل‌های پوستهٔ بسته‌بندی‌شده را بدون ویرایش خود پوسته جایگزین کنید، از `site-theme/` استفاده کنید.

نمونه‌ها:

1. `site-theme/partials/header.html`
2. `site-theme/layouts/document.html`
3. `site-theme/styles/overrides.css`
4. `site-theme/assets/...`

`wg theme eject <path>` یک فایل را از پوستهٔ فعال به `site-theme/` کپی می‌کند تا سفارشی‌سازی را از آن آغاز کنید.

## فایل‌های ایستا و سبک‌ها

ساخت فایل‌های ایستا را از چند جا کپی می‌کند:

1. CSS پوسته و فایل‌های ایستای پوسته
2. `styles/`
3. هر پوشه‌ای که در `build.asset_dirs` آمده
4. فایل‌های ایستای جایگزین اختیاری در `site-theme/assets`

سبک‌های پوسته در قالب‌ها با `stylesheets` و اسکریپت‌ها با `scripts` در دسترس‌اند.

نمونهٔ تکه‌ای از قالب:

```html
{% for css_path in stylesheets %}
<link rel="stylesheet" href="{{ css_path }}">
{% endfor %}
```

## فایل‌های داده

داده‌های ساخت‌یافته می‌توانند در `content.data_dir` باشند که پیش‌فرض آن `source/data` است.

نوع فایل‌های پشتیبانی‌شده:

1. `.json`
2. `.yaml`
3. `.yml`

نمونه:

```text
source/data/products/widget.yaml
```

در قالب‌ها این‌طور در دسترس است:

```text
site_data["products"]["widget"]
```

## خروجی JSON

وقتی frontend بی‌سر (headless) یا ترکیبی می‌خواهید، خروجی JSON را فعال کنید:

```yaml
experimental:
  export_data:
    enabled: true
    output_dir: ./output/data
    include_collections: []
```

این ساخت این‌ها را می‌نویسد:

1. `output/data/site.json`
2. یک `page.json` برای هر صفحهٔ ساخته‌شده

اگر `include_collections` خالی نباشد، فقط همان مجموعه‌ها خروجی می‌گیرند.

## llms.txt برای عامل‌های هوش مصنوعی

عامل‌های هوش مصنوعی و دستیارهای کدنویسی می‌توانند سایت را از روی یک فهرست کوتاه
Markdown راحت‌تر بخوانند. خروجی اختیاری `llms.txt` را فعال کنید (نگاه کنید به <https://llmstxt.org/>):

```yaml
llms:
  enabled: true        # writes llms.txt
  full_output: false   # also writes llms-full.txt
```

هر دو گزینه به‌طور پیش‌فرض خاموش‌اند، پس ساخت‌های موجود تغییری نمی‌کنند.

با `llms.enabled: true`، ساخت سایت فایل `llms.txt` را در پوشهٔ خروجی می‌نویسد:

1. `# ` و پس از آن `site.name` (یا `Website Generator` اگر خالی باشد)
2. `> ` و پس از آن `site.description` (اگر خالی باشد نوشته نمی‌شود)
3. یک بخش `## ` برای هر مجموعه، به ترتیب `content.collections`، با عنوان
   `title` صفحهٔ فهرست مجموعه اگر وجود داشته باشد
4. یک خط `- [title](absolute URL): summary` برای هر صفحه؛ اگر صفحه `summary`
   نداشته باشد از `description` استفاده می‌شود و اگر هیچ‌کدام نباشد بخش `: ...` نوشته نمی‌شود

صفحه‌ها همان‌هایی هستند که نمایهٔ جست‌وجو فهرست می‌کند: پیش‌نویس‌ها، صفحهٔ 404،
فهرست مجموعه‌ها، صفحه‌های برچسب و دسته، و صفحه‌های دارای `search: false` یا
`noindex: true` کنار گذاشته می‌شوند. پیوندها مانند `sitemap.xml` مطلق و
درصد-کدگذاری‌شده هستند و `site.base_url` و `site.base_path` را رعایت می‌کنند.

اگر `llms.full_output: true` هم باشد، ساخت سایت `llms-full.txt` را نیز با همان
صفحه‌ها و همان ترتیب می‌نویسد. هر صفحه با یک عنوان `## title` و نشانی مطلقش
شروع می‌شود و پس از آن Markdown صفحه بدون front matter می‌آید.

صفحه‌هایی که از `blocks` در front matter ساخته می‌شوند (صفحه‌های محصول و
صفحه‌های فرود بلوکی) متن خوانای هر بلوک را هم دارند، مانند عنوان‌ها،
بندها، پرسش و پاسخ‌های FAQ و پیوندهای کنش. صفحه‌های محصول جزئیاتی را که
قالبشان نشان می‌دهد اضافه می‌کنند: قیمت، موجودی، SKU، توضیح، گونه‌ها،
نکته‌های برجسته، ارسال، زمان آماده‌سازی و مشخصات. HTML بلوک‌ها به متن ساده
تبدیل می‌شود، پس هیچ تگ HTML خامی نوشته نمی‌شود.

## Tailwind CSS

پشتیبانی Tailwind اختیاری است و به Node.js نیاز دارد.

آن را در `config.yaml` فعال کنید:

```yaml
experimental:
  tailwind:
    enabled: true
    input: ./styles/tailwind.input.css
    output: ./styles/tailwind.css
    config: ./tailwind.config.js
    minify: false
```

ساخت Tailwind را اجرا می‌کند و فایل کامپایل‌شده را در `styles/tailwind.css` می‌نویسد که سپس به خروجی نهایی کپی می‌شود.

## آوردن frontend دلخواه

برنامهٔ React/Next.js همراه (`react-app/`) حذف شده است. بخش‌های تعاملی سایت از جزیره‌های frontend داخلی استفاده می‌کنند که جاوااسکریپت ساده هستند و به Node.js نیاز ندارند: جست‌وجوی سمت کاربر، و جزیره‌های سبد خرید، پرداخت و وضعیت سفارش در فروشگاه.

اگر با این حال یک frontend جدا می‌خواهید (مثلاً برنامه‌ای با React، Vue یا Svelte که با ابزارهای خودش ساخته می‌شود)، ساخت دو قطعه در اختیارتان می‌گذارد:

1. خروجی JSON (`experimental.export_data`) فایل `output/data/site.json` و یک `page.json` برای هر صفحه را می‌نویسد که frontend شما می‌تواند آن‌ها را بخواند.
2. یک `custom_framework_target` در `frontend.targets` پوشه‌ای از فایل‌های از پیش ساخته‌شده را در زیرپوشه‌ای از سایت کپی می‌کند.

```yaml
experimental:
  export_data:
    enabled: true
    output_dir: ./output/data

frontend:
  targets:
    - type: custom_framework_target
      name: app
      source_dir: ./my-frontend/dist   # built beforehand with your frontend's own tools
      export_subdir: app               # copied to output/app/
```

ابتدا frontend خود را بسازید و سپس `wg build` را اجرا کنید. فایل‌های کپی‌شده آنگاه در این نشانی در دسترس‌اند:

```text
http://127.0.0.1:8000/app/
```

پیکربندی‌های قدیمی که هنوز `experimental.react` دارند کار می‌کنند: این کلید نادیده گرفته می‌شود و ساخت هشداری ثبت می‌کند که به همین بخش ارجاع می‌دهد.

## روند کار پیشنهادی

1. با `wg init` یا ساختار مخزن نمونه آغاز کنید
2. مجموعه‌ها را در `config.yaml` تعریف کنید
3. محتوای Markdown را در `source/` بیفزایید
4. یک پوسته انتخاب و `theme.settings.yaml` را تنظیم کنید
5. فقط فایل‌هایی را که لازم دارید در `site-theme/` جایگزین کنید
6. هنگام ویرایش `wg watch` را اجرا کنید
7. پیش از انتشار با `wg build` بسازید

## مشکلات رایج

1. `wg serve` شکست می‌خورد چون `output/` وجود ندارد
   ابتدا `wg build` را اجرا کنید یا از `wg serve --build-first` استفاده کنید

2. یک پیوند ناوبری نمایش داده نمی‌شود
   بررسی کنید صفحه یا فهرست مجموعهٔ مقصد واقعاً وجود دارد

3. سبک‌های Tailwind نیستند
   مطمئن شوید `experimental.tailwind.enabled: true` تنظیم شده و Node.js نصب است

4. frontend دلخواه شما در خروجی نیست
   بررسی کنید ورودی `custom_framework_target` یک `source_dir` موجود داشته باشد و پس از ساخت `output/<export_subdir>/` فایل‌های کپی‌شده را داشته باشد

5. جایگزینی پوسته نادیده گرفته می‌شود
   بررسی کنید مسیر فایل جایگزین درون `site-theme/` دقیقاً با مسیر فایل پوسته یکی باشد

## اسناد مرتبط

1. `README.md` برای سریع‌ترین نمای کلی
2. `docs/developer/DEVELOPER_GUIDE.fa.md` برای جزئیات معماری و گسترش
3. `ARCHITECTURE.fa.md` برای یادداشت‌های طراحی گسترده‌تر
