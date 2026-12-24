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

## بررسی پیش از انتشار

`wg check` سایت را می‌سازد و HTML نوشته‌شده را بررسی می‌کند، تا پیوند شکسته
هرگز منتشر نشود. با `--no-build` پوشهٔ خروجی موجود بدون ساخت دوباره بررسی می‌شود.
مرجع کامل، همراه با یک گزارش نمونه، در [بررسی سایت](checking.md) است.

```bash
wg check
wg check --no-build --strict
wg check --json > check-report.json
```

**خطاها** (فرمان با کد ۱ تمام می‌شود):

- پیوند داخلی شکسته: `href` یا `src` که به صفحه یا فایلی اشاره می‌کند که در
  خروجی نیست (صفحه‌ها، شیوه‌نامه‌ها، اسکریپت‌ها، رسانه‌ها و `srcset`)؛
- لنگر شکسته: `#id` که هیچ عنصری در صفحهٔ مقصد ندارد؛
- تصویر گم‌شده: `<img>` (یا منبع `<picture>` و poster ویدئو) که فایلش در
  خروجی نیست، یا `src` خالی؛
- نشانی نسبت‌به‌ریشه که با `site.base_path` شروع نمی‌شود و روی یک زیرمسیر مثل
  `https://user.github.io/repo/` می‌شکند.

**هشدارها** (کد خروج 0 می‌ماند مگر با `--strict`):

- `<img>` بدون ویژگی `alt`. `alt=""` پذیرفته می‌شود: یعنی تصویر عمداً تزئینی
  است (`role="presentation"` هم همین‌طور).

نشانی‌های روی `site.base_url` خودتان مثل پیوند داخلی بررسی می‌شوند؛ `mailto:`،
`tel:` و سایت‌های دیگر بررسی نمی‌شوند. نام فایل‌ها دقیقاً مقایسه می‌شود، پس
پیوندی مثل `/Blog/` که روی macOS یا ویندوز کار می‌کند ولی روی سرور لینوکس نه،
گزارش می‌شود. گزارش هر مشکل را با فایل، شمارهٔ خط و عنصر، گروه‌بندی‌شده بر
اساس نوع، می‌آورد و با یک خلاصه تمام می‌شود. کدهای خروج: 0 سالم، 1 مشکل،
2 چیزی برای بررسی نبود (پوشهٔ خروجی یا صفحه‌ای وجود ندارد).

| گزینه | اثر |
| --- | --- |
| `--config PATH` | فایل پیکربندی (پیش‌فرض `config.yaml`). |
| `--no-build` | پوشهٔ خروجی موجود را بدون ساخت بررسی می‌کند. |
| `--strict` | هشدارها هم فرمان را ناموفق می‌کنند. |
| `--json` | گزارش را به‌صورت JSON چاپ می‌کند (`ok`، `summary`، `problems`). |
| `--external` | پیوندهای بیرونی `http(s)` را هم درخواست می‌کند. پیوندی که پاسخ ندهد هشدار است، نه خطا. |
| `--timeout SECONDS` | زمان انتظار برای هر پیوند بیرونی (پیش‌فرض 10). |
| `--force` | مثل `wg build` اجازهٔ `build.output_directory` بیرون از پروژه. |

برای اینکه بخشی از انتشار با GitHub Actions باشد، آن را بین ساخت و بارگذاری
اجرا کنید:

```yaml
- run: wg build --config config.yaml
- run: wg check --no-build --strict --config config.yaml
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

## پشتیبان‌گیری از سایت

`wg backup` پیکربندی سایت (`config.yaml`)، محتوا، فایل‌های داده،
`theme.settings.yaml`، بازنویسی‌های پوستهٔ سایت و دارایی‌ها را در یک بایگانی قابل
حمل `.tar.gz` بسته‌بندی می‌کند تا جابه‌جایی میزبان در یک مرحله انجام شود. رازها
(`.env`، `.env.*`، کلیدها، گواهی‌ها و فایل‌های اعتبارنامه)، پوشه‌های کنترل نسخه
(`.git`)، محیط مجازی، کش‌ها، پشتیبان‌های قبلی و پوشهٔ خروجی ساخت همیشه کنار
گذاشته می‌شوند.

```bash
wg backup
wg backup --output ./backups/before-move.tar.gz
wg backup --output /tmp/site-backup.tar.gz --force
wg backup --verify
wg backup --verify ./backups/before-move.tar.gz
```

نوشتن بایگانی بیرون از پوشهٔ پروژه نیازمند گزینهٔ `--force` است. با افزودن
`--verify`، سلامت بایگانی، ایمنی مسیر اعضا (نبود `..`، مسیر مطلق یا پیوند
نمادین)، وجود `config.yaml` و نبود رازها یا فایل‌های مستثنی بررسی می‌شود.
اگر پس از `--verify` مسیر یک بایگانی موجود را بدهید، بدون ساخت پشتیبان جدید
همان بایگانی راستی‌آزمایی می‌شود.
