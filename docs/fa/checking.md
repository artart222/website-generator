# بررسی سایت

[English](../en/checking.md) · [همهٔ زبان‌ها](../index.md)

`wg check` فایل‌های HTML ساخته‌شده را می‌خواند و پیوندها و تصویرهایی را که
برای بازدیدکننده خراب خواهند بود، پیش از او به شما نشان می‌دهد. فقط از کتابخانهٔ
استاندارد پایتون استفاده می‌کند، به سرور و اینترنت نیاز ندارد و وقتی مشکلی پیدا
کند با کد خروج غیرصفر تمام می‌شود، پس روی لپ‌تاپ شما و در CI یک‌جور کار می‌کند.

## اجرا

```bash
wg check
```

به‌طور پیش‌فرض اول سایت را می‌سازد (مثل `wg build`) و بعد پوشهٔ خروجی را
بررسی می‌کند. برای بررسی پوشهٔ خروجی‌ای که قبلاً ساخته‌اید، `--no-build` را اضافه کنید:

```bash
wg build
wg check --no-build
```

## نمونهٔ گزارش

این گزارش یک سایت کوچک است که عمداً خراب شده: پیوندی به صفحه‌ای که وجود ندارد،
دو لنگر بدون `id` متناظر، تصویری که در خروجی نیست و تصویری بدون ویژگی `alt`.

```text
Errors (4)
  Broken internal link (1)
    blog/first-post/index.html:72:58  <a href="/guides/setup/">
      /guides/setup is not in the output
  Broken anchor (no element with that id) (2)
    blog/first-post/index.html:73:12  <a href="/about/#results">
      no element with id "results" on /about
    blog/first-post/index.html:73:58  <a href="#intro">
      no element with id "intro" on this page
  Missing image (1)
    blog/first-post/index.html:75:4  <img alt="Team photo" src="/assets/team.jpg" />
      /assets/team.jpg is not in the output

Warnings (1)
  Image without alt attribute (1)
    blog/first-post/index.html:77:4  <img src="/assets/logo.png">
      <img> has no alt attribute (use alt="" for a decorative image)

Checked 4 pages, 51 internal links: 4 errors, 1 warning (1 broken-link, 2 broken-anchor, 1 missing-image, 1 missing-alt)
```

مشکل‌ها اول بر اساس شدت و بعد بر اساس نوع گروه‌بندی می‌شوند. هر مورد فایل
داخل پوشهٔ خروجی، خط و ستون تگ و خود تگ را نشان می‌دهد؛ خط دوم می‌گوید چه
چیزی اشتباه است. آخرین خط خلاصه است. (متن گزارش همیشه انگلیسی است.)

## چه چیزهایی بررسی می‌شود

**خطاها** (فرمان با کد 1 تمام می‌شود):

- **پیوند داخلی شکسته**: `href` یا `src` در صفحه، شیوه‌نامه، اسکریپت،
  `<iframe>`، صوت، ویدئو یا `srcset` که به صفحه یا فایلی اشاره می‌کند که در
  خروجی نیست. پیوند به یک پوشه به `index.html` داخل آن نیاز دارد.
- **لنگر شکسته**: `#id` (یا `<a name>`) که هیچ عنصری در صفحهٔ مقصد ندارد.
  `#top` همیشه پذیرفته می‌شود.
- **تصویر گم‌شده**: `<img>`، منبع `<picture>` یا `poster` ویدئو که فایلش در
  خروجی نیست، یا `src` خالی.
- **بیرون از `site.base_path`**: نشانی نسبت‌به‌ریشه مثل `/about/` در سایتی که
  زیر `/repo/` منتشر می‌شود و با مسیر پایه شروع نمی‌شود. روی لپ‌تاپ شما کار می‌کند
  و روی GitHub Pages می‌شکند.
- **فایل‌های llms**: فقط وقتی `llms.enabled` روشن است، `llms.txt` (و اگر
  `llms.full_output` هم روشن باشد `llms-full.txt`) باید در خروجی باشد، متنی
  داشته باشد، UTF-8 معتبر باشد و با سرتیتر `# ` شامل نام سایت شروع شود. با
  عنوان‌های *Missing llms file*، *Empty llms file* یا *Malformed llms file*
  گزارش می‌شود. وقتی این گزینه خاموش است چیزی بررسی نمی‌شود.
- **محصولات منتشرشده**: هر محصول منتشرشده (نه `draft: true`، `published: false` یا
  `status: draft`/`unpublished`/`archived`) باید دست‌کم یک تصویر (`image` یا
  `images`)، یک `sku` غیرخالی (یا SKU نخستین تنوع) و یک قیمت عددی مثبت معتبر
  (به‌طور پیش‌فرض ریال) داشته باشد. با عنوان‌های *Published product missing image*،
  *Published product missing SKU* یا *Published product missing or invalid Rial price*
  گزارش می‌شود تا محصولات ناقص وارد `sitemap.xml` و `llms.txt` نشوند.

**هشدارها** (کد خروج 0 می‌ماند مگر با `--strict`):

- **تصویر بدون ویژگی alt**: `<img>` بدون `alt`. `alt=""` خالی پذیرفته می‌شود
  چون می‌گوید تصویر عمداً تزئینی است (`role="presentation"` و `role="none"` هم
  پذیرفته می‌شوند).
- **پیوند بیرونی پاسخ نداد**: فقط با `--external`، پایین‌تر را ببینید.

نشانی‌های روی `site.base_url` خودتان مثل پیوند داخلی بررسی می‌شوند. پیوندهای
`mailto:`، `tel:`، `javascript:` و `data:` و پیوند به سایت‌های دیگر دنبال
نمی‌شوند. نام فایل‌ها دقیقاً مقایسه می‌شود، پس `/Blog/` گزارش می‌شود، هرچند
روی دیسکی که به حروف بزرگ و کوچک حساس نیست (مثل macOS یا ویندوز) کار می‌کند و روی
سرور لینوکس شکست می‌خورد. این‌ها بررسی نمی‌شوند: `url()` داخل فایل‌های CSS،
پیوندهایی که جاوااسکریپت می‌سازد و تگ‌های `<meta>`.

## گزینه‌ها و کدهای خروج

| گزینه | اثر |
| --- | --- |
| `--config PATH` | فایل پیکربندی (پیش‌فرض `config.yaml`). |
| `--no-build` | پوشهٔ خروجی موجود را بدون ساخت بررسی می‌کند. |
| `--strict` | هشدارها هم فرمان را ناموفق می‌کنند. |
| `--json` | گزارش را به‌جای متن به‌صورت JSON چاپ می‌کند. |
| `--external` | پیوندهای بیرونی `http(s)` را هم درخواست می‌کند؛ پیوندی که پاسخ ندهد هشدار است. |
| `--timeout SECONDS` | زمان انتظار برای هر پیوند بیرونی (پیش‌فرض 10). |
| `--force` | مثل `wg build` اجازهٔ `build.output_directory` بیرون از پروژه. |

| کد خروج | معنی |
| --- | --- |
| 0 | خطایی نیست (و با `--strict` هشداری هم نیست). |
| 1 | دست‌کم یک خطا، یا با `--strict` یک هشدار. |
| 2 | چیزی برای بررسی نبود: پوشهٔ خروجی یا صفحه‌های HTML آن وجود ندارد. |

پیام‌های ساخت به stderr می‌روند، پس `wg check --json > report.json` فقط
گزارش را می‌نویسد. این ابتدای آن است (فهرست مشکل‌ها به یک مورد کوتاه شده):

```json
{
  "ok": false,
  "summary": {
    "pages": 4,
    "links": 51,
    "external": 0,
    "errors": 4,
    "warnings": 1
  },
  "problems": [
    {
      "severity": "error",
      "rule": "broken-anchor",
      "file": "blog/first-post/index.html",
      "line": 73,
      "column": 12,
      "element": "<a href=\"/about/#results\">",
      "target": "/about/#results",
      "message": "no element with id \"results\" on /about"
    }
  ]
}
```

`ok` وقتی درست است که با گزینه‌هایی که داده‌اید کد خروج 0 می‌شد.

پیوندهای بیرونی تا نخواهید درخواست نمی‌شوند. با `--external` هر نشانی
`http(s)` متمایز با مهلت بالا درخواست می‌شود (اول `HEAD` و اگر شکست خورد
`GET`). پیوندی که پاسخ ندهد فقط هشدار است، چون از کار افتادن سایت دیگری نباید
جلوی انتشار سایت شما را بگیرد.

## استفاده در CI و پیش از انتشار

آن را بین ساخت و بارگذاری اجرا کنید تا پیوند شکسته هرگز منتشر نشود. اگر
می‌خواهید متن جایگزین تصویر عادت بماند، هشدارها هم باید مانع شوند؛ پس
`--strict` بگذارید:

```yaml
- name: Build
  run: wg build --config config.yaml
- name: Check links and images
  run: wg check --no-build --strict --config config.yaml
```

سایت artart.dev دقیقاً همین کار را در
`.github/workflows/deploy-artart.yml` و پیش از مرحلهٔ کپی فایل‌ها به سرور
انجام می‌دهد. مقصدهای انتشار را در [انتشار](deploy.md) ببینید.
