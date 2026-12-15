# انتشار روی GitHub Pages

[English](../en/github-pages.md)

`wg build` کل سایت را به‌صورت فایل‌های استاتیک در
`build.output_directory` (پیش‌فرض `./output`) می‌نویسد. GitHub Pages
می‌تواند همین پوشه را مستقیم سرو کند. این صفحه یک workflow برای GitHub Actions
نشان می‌دهد که سایت را می‌سازد و منتشر می‌کند. اگر به‌جای آن می‌خواهید خروجی را
با `wg deploy` به شاخهٔ `gh-pages` بفرستید، [انتشار](deploy.md) را ببینید.

## سایت‌های پروژه و `site.base_path`

سایت کاربر یا سازمان (`https://<you>.github.io/`) از ریشه سرو می‌شود. سایت
پروژه زیر نام مخزن سرو می‌شود، برای نمونه
`https://<you>.github.io/<repo>/`. برای سایت پروژه `site.base_url` را روی
همین نشانی بگذارید یا `site.base_path: /<repo>` را تنظیم کنید؛ آن‌گاه هر
پیوند، فایل، فید و ورودی نقشهٔ سایت پیشوند `/<repo>` می‌گیرد (بخش
[پیکربندی](configuration.md) را ببینید).

```yaml
site:
  base_url: https://<you>.github.io/<repo>
```

## روشن کردن GitHub Pages

در مخزن، **Settings > Pages** را باز کنید و **Source** را روی
**GitHub Actions** بگذارید.

## workflow برای GitHub Actions

این را با نام `.github/workflows/pages.yml` ذخیره کنید. مولد را از PyPI نصب
می‌کند، سایت را می‌سازد، آن را با `wg check` بررسی می‌کند و خروجی را با
actionهای رسمی `actions/upload-pages-artifact` و `actions/deploy-pages`
منتشر می‌کند. اگر سایت شما هنگام ساخت به بسته‌های فروشگاه یا استودیو نیاز دارد،
به‌جای آن `website-generator[all]` را نصب کنید.

```yaml
name: Deploy to GitHub Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: python -m pip install website-generator
      - run: wg build --config config.yaml
      - run: wg check --no-build --strict --config config.yaml
      - run: touch output/.nojekyll
      - uses: actions/upload-pages-artifact@v5
        with:
          path: output

  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v5
```

`.nojekyll` به GitHub Pages می‌گوید فایل‌ها را با Jekyll پردازش نکند، چون
Jekyll پوشه‌هایی را که نامشان با زیرخط شروع می‌شود نادیده می‌گیرد. اگر پوشهٔ
خروجی شما `output` نیست، `path:` و خط `touch` را مطابق
`build.output_directory` تغییر دهید.

## جست‌وجو و جاوااسکریپت

جست‌وجوی سمت کاربر به جاوااسکریپت نیاز دارد. ساخت سایت `search-index.json` و
یک اسکریپت کوچک می‌نویسد و جست‌وجو در مرورگر بازدیدکننده انجام می‌شود. کادر
جست‌وجو تا اجرای آن اسکریپت پنهان است، پس بازدیدکننده‌ای که جاوااسکریپت ندارد
(یا آن را خاموش کرده) کادر جست‌وجو را نمی‌بیند و چیز خرابی هم نمی‌بیند؛ همهٔ
صفحه‌ها همچنان از راه پیمایش و پیوندها در دسترس‌اند. جست‌وجویی که بدون
جاوااسکریپت کار کند وجود ندارد.
