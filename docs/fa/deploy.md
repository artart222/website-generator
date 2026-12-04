# انتشار

[English](../en/deploy.md)

## مقصدها

`wg deploy [target]` سایت را می‌سازد و منتشر می‌کند. مقصدها در
`config.yaml` تعریف می‌شوند؛ رازها هرگز آنجا نیستند.

```yaml
deploy:
  default: pages
  targets:
    vps:
      adapter: same_server
      root: /var/www/example.com
      reload_command: [sudo, systemctl, reload, nginx]
    pages:
      adapter: github_pages
    cloudflare:
      adapter: cloudflare_pages
      project: my-site
      mode: wrangler
```

`wg deploy --list` مقصدها را نشان می‌دهد، `--dry-run` دستورها را بدون اجرا
چاپ می‌کند و `--json` نتیجه را برای اسکریپت‌ها چاپ می‌کند.

## سرور خودتان

`same_server` خروجی را از راه یک پوشهٔ موقت در ریشهٔ وب کپی می‌کند، جابه‌جا
می‌کند و `reload_command` را اجرا می‌کند تا بازدیدکننده هرگز سایت نیمه‌کپی‌شده
نبیند. با `keep_previous: true` نسخهٔ قبلی در `<root>.previous` می‌ماند.

## GitHub Pages

`github_pages` خروجی را به شاخهٔ `gh-pages` مخزن `origin` (یا `repository:`)
می‌فرستد، همراه با `.nojekyll` و `cname` اختیاری. برای سایت پروژه
`site.base_url` را `https://<you>.github.io/<repo>` بگذارید؛ اگر `base_path`
هم‌خوان نباشد، انتشار انجام نمی‌شود. برای push با HTTPS نام یک متغیر محیطی
را با `token_env: GITHUB_TOKEN` بدهید.

```bash
wg deploy pages --dry-run
wg deploy pages
```

## Cloudflare Pages

`mode: wrangler` دستور `wrangler pages deploy` را با `CLOUDFLARE_API_TOKEN`
(و `CLOUDFLARE_ACCOUNT_ID`) از محیط اجرا می‌کند. wrangler باید از قبل نصب
باشد؛ هیچ‌وقت در لحظه دانلود نمی‌شود. `mode: git` به‌جای آن خروجی را به مخزنی
که به Cloudflare Pages وصل است push می‌کند.

```bash
export CLOUDFLARE_API_TOKEN=...   # from your shell, never from config.yaml
wg deploy cloudflare
```

## پرداخت روی مبدأ جداگانه

Pages فقط فایل استاتیک سرو می‌کند. runtime را روی یک VPS اجرا کنید
([داکر کامپوز](docker.md) را ببینید)، `public_base_url` مربوط به runtime را
در `config.yaml` نشانی VPS بگذارید و مبدأ Pages را با `WG_SITE_ORIGIN` مجاز کنید.

## چند سایت روی یک سرور

یک runtime (و استودیویی که سرو می‌کند) می‌تواند چند سایت را اجرا کند. سایت‌ها
را در یک فایل YAML فهرست کنید و `WG_SITES_FILE` را به آن اشاره دهید:

```yaml
sites:
  - key: tea                       # حروف کوچک، رقم و خط تیره؛ روی هر ردیف ذخیره می‌شود
    name: Tea House
    config: /srv/sites/tea/config.yaml
    hosts: [tea.example, www.tea.example]
  - key: books
    config: /srv/sites/books/config.yaml
    path: /books                   # انتخاب با پیشوند مسیر به جای میزبان
  - key: main
    config: /srv/sites/main/config.yaml
    default: true                  # درخواست‌هایی که با هیچ چیز دیگر جور نیستند
```

هر درخواست به یک سایت می‌رود: اول بر اساس میزبان، بعد بلندترین پیشوند مسیر
منطبق، بعد سایت `default`؛ درخواستی که با هیچ‌کدام جور نباشد ۴۰۴ می‌گیرد. در
سایت مسیری، پیشوند جزء همهٔ نشانی‌هایی است که runtime و استودیو می‌سازند
(`/books/studio/`، `/books/checkout/session`). همهٔ میزبان‌ها را به
`DJANGO_ALLOWED_HOSTS` اضافه کنید. سایت‌های مسیری روی یک میزبان کوکی‌های آن را
مشترک دارند، پس به سایت‌هایی که کارکنان جدا دارند میزبان جدا بدهید.

جدا برای هر سایت: محصولات، گونه‌ها، موجودی، سفارش‌ها، پرداخت‌ها، کدهای تخفیف،
صف رویدادها، گزارش ممیزی، بیلدهای استودیو و گزارش فعالیت استودیو (نامک محصول،
SKU یا کد تخفیف فقط باید در سایت خودش یکتا باشد)، تنظیمات یکپارچه‌سازی و
پرداخت (از `config.yaml` همان سایت)، صفحه‌ها، قالب، سطل بازیافت و پشتیبان‌های
استودیو، و خروجی حسابداری (`orders.jsonl` می‌شود `orders.<key>.jsonl`؛ مسیر
پیش‌فرض زیر `sites/<key>/` در `WG_RUNTIME_DATA_DIR` است). انتشار استودیو روی
همین سرور در `WG_STUDIO_PUBLISH_DIR/<key>` نوشته می‌شود. کاربران و نقش‌های
استودیو بین همهٔ سایت‌ها مشترک‌اند و پایگاه دادهٔ استودیو هم: `WG_STUDIO_DATA_DIR`
را پوشه‌ای بیرون از سایت‌ها بگذارید. بدون `WG_SITES_FILE` هیچ چیز تغییر نمی‌کند.

انتقال یک پایگاه دادهٔ تک‌سایتی موجود: ردیف‌های آن هنوز سایتی ندارند و در هیچ
سایتی نشان داده نمی‌شوند. از پایگاه داده پشتیبان بگیرید، مهاجرت‌ها
(`runtime.0008`، `wg_studio.0004`) را اجرا کنید و بعد:

```bash
python wg_runtime/manage.py assign_site_data tea          # نشان می‌دهد چه جابه‌جا می‌شود
python wg_runtime/manage.py assign_site_data tea --apply  # جابه‌جا می‌کند، در یک تراکنش
python wg_runtime/manage.py check --database default      # تا وقتی ردیف بی‌سایت هست هشدار می‌دهد
```
