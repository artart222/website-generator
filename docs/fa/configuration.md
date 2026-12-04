# پیکربندی

[English](../en/configuration.md)

## فایل پیکربندی

`config.yaml` (با `version: 2`) سایت، مجموعه‌ها (collections)، قالب، بیلد و
افزونه‌ها را تعریف می‌کند. مسیرها نسبت به خود فایل پیکربندی هستند.

```yaml
version: 2
site:
  name: Bazaar Atelier
  language: fa
  base_url: https://example.com
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route: {prefix: blog}
theme:
  name: minimal-blog
build:
  output_directory: ./output
  template_engine: django
```

## سایت در زیرمسیر (`base_path`)

سایت پروژه در GitHub Pages در نشانی `https://you.github.io/repo/` قرار
می‌گیرد. `site.base_url` را همین نشانی بگذارید (یا `site.base_path: /repo`)
تا همهٔ پیوندها، فایل‌ها، فید و نقشهٔ سایت پیشوند `/repo` بگیرند. `wg serve`
هم سایت را با همین پیشوند سرو می‌کند تا بتوانید آن را محلی بررسی کنید.

## افزونه‌ها و پلاگین‌ها

افزونه‌ها و پلاگین‌ها در یک فهرست مرتب فعال می‌شوند:

```yaml
extensions:
  enabled:
    - wg-commerce
    - wg-seo
    - wg-sitemap
    - TaxonomyPlugin
    - FeedPlugin
```

پلاگین‌های داخلی با نام کلاس و پلاگین‌های خودتان با `module:Class` معرفی
می‌شوند. کلید قدیمی `plugins:` هنوز کار می‌کند ولی هشدار منسوخ‌شدن می‌دهد.

## موتورهای قالب

`build.template_engine` یا `django` (پیش‌فرض) است یا `jinja` (با نصب
`wg-core[jinja]`). هر قالب در `theme.yaml` موتوری را که برایش نوشته شده
اعلام می‌کند؛ اگر هم‌خوان نباشد، بیلد با خطای روشن متوقف می‌شود.

## ساخت موازی

سایت‌های بزرگ وقتی صفحه‌ها هم‌زمان با چند کارگر تبدیل و رندر شوند سریع‌تر
ساخته می‌شوند:

```yaml
build:
  workers: auto        # a number, or auto (one per CPU); 1 = serial (default)
  parallel_mode: auto  # auto, process or thread
```

`wg build -j 4` (یا `--workers auto`) برای یک ساخت جای `build.workers` را
می‌گیرد. خروجی بایت به بایت همان خروجی ساخت ترتیبی است: تبدیل Markdown و
رندر قالب در کارگرها انجام می‌شود، ولی نوشتن فایل‌ها و قلاب‌های پلاگین در
فرایند اصلی و به ترتیب صفحه‌ها اجرا می‌شوند. با `parallel_mode: auto` ساخت
هرجا سیستم‌عامل پشتیبانی کند (لینوکس، macOS) فرایندهای کارگر fork می‌کند و
در غیر این صورت، یا وقتی ساخت درون یک سرور مثل `wg serve` یا استودیو اجرا
می‌شود، از نخ‌ها (thread) استفاده می‌کند. ساخت موازی همهٔ قلاب‌های
`before_page_rendered` را پیش از رندر نخستین صفحه اجرا می‌کند و سپس
قلاب‌های `after_page_rendered` را به ترتیب صفحه‌ها؛ پلاگینی که لازم دارد
قلاب‌های پیش و پس از یک صفحه پشت سر هم اجرا شوند باید `workers: 1` را نگه
دارد.
