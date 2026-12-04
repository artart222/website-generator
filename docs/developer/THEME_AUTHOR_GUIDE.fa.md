# راهنمای نویسندگان پوسته

[English](THEME_AUTHOR_GUIDE.md)

این راهنما شرح می‌دهد چطور برای تولیدکنندهٔ سایت یک بستهٔ پوسته (theme) بنویسید.

## ساختار پوسته

بستهٔ پوسته باید این‌ها را داشته باشد:

- `templates/` — قالب‌های جنگو برای رندر صفحه‌ها
- `styles/` — CSS پوسته یا سبک‌های ورودی Tailwind
- `theme.settings.yaml` — پیکربندی اختیاری پوسته
- `assets/` — فایل‌های ایستایی که در خروجی ساخت کپی می‌شوند

نمونهٔ ساختار:

```
themes/my-theme/
  templates/
    base.html
    layouts/
      document.html
      collection.html
  styles/
    tailwind.css
  assets/
    images/
    fonts/
  theme.settings.yaml
```

## تنظیمات پوسته

`theme.settings.yaml` می‌تواند پیش‌فرض‌های ویژهٔ پوسته، مسیر فایل‌های ایستا و تزریق سبک را تعریف کند.

نمونه:

```yaml
theme_name: My Theme
primary_color: #1a202c
extra_css_urls: []
```

## چیدمان‌های پوسته

تولیدکننده انتظار دارد چیدمان‌های پوسته با نام‌های `layout` پیکربندی‌شده یکی باشند.

نام‌های رایج چیدمان:

- `document`
- `collection`
- `index`
- `product`

از `base.html` یا یک قالب پوشش مشترک استفاده کنید تا اسکلت صفحه و ساختار سرصفحه و پاصفحه در یک جا متمرکز شود.

### قرارداد پوسته و بازگشت

- **الزامی:** `layouts/document.html` (و `base.html` که آن را گسترش می‌دهد). پوسته‌ای بدون چیدمان `document` ساخت را با یک `TemplateError` روشن متوقف می‌کند.
- **اختیاری:** هر چیدمان دیگر (`collection`، `not_found`، `product` یا هر نام سفارشی). چیدمانی که در `theme.yaml` نیامده به‌صورت `layouts/<name>.html` جست‌وجو می‌شود، ابتدا در پوسته و سپس در افزونه‌های فعال (`wg-commerce` چیدمان `layouts/product.html` را دارد که `layouts/base.html` شما را گسترش می‌دهد). وقتی هیچ‌کدام آن را نداشته باشند، صفحه با `document` رندر می‌شود و ساخت برای هر چیدمان ناموجود یک هشدار ثبت می‌کند. پس تعویض پوستهٔ یک سایت فروشگاهی با پوستهٔ وبلاگ یا مستندات همچنان ساخته می‌شود. برای تغییر ظاهر صفحه‌های محصول، `layouts/product.html` خودتان را بیفزایید؛ پوسته‌های همراه دیگر آن را ندارند.
- **بلوک‌ها:** نوع بلوکی که قالب `blocks/<type>.html` ندارد با یک هشدار نادیده گرفته می‌شود.

## جایگزینی‌های محلی

جایگزینی‌های ویژهٔ پروژه در `site-theme/` هستند و بر فایل‌های پوستهٔ بسته‌بندی‌شده مقدم‌اند.

نمونهٔ مسیر جایگزینی:

```
site-theme/templates/layouts/document.html
```

## قراردادهای رندر

- برای HTML رندرشدهٔ صفحه از متغیر بافت `content` استفاده کنید
- از `page_title`، `page_description` و `page_url` در بافت صفحهٔ ساخته‌شده استفاده کنید
- برای بخش‌های اختیاری مانند `hero`، `sidebar` یا `footer` بلوک‌های قالب ویژهٔ پوسته بیفزایید

### گریز (escaping)

گریز خودکار جنگو برای همهٔ قالب‌های پوسته روشن است. آن را نگه دارید: `|safe` را فقط برای HTMLی به کار ببرید که نویسندهٔ سایت آگاهانه نوشته است (`content`، `rendered_blocks`، `html` یک بلوک متن غنی). عنوان‌ها، خلاصه‌ها، برچسب‌های ناوبری، فرادادهٔ محصول و دیگر مقدارهای front matter متن ساده‌اند و هم در قالب‌ها و هم در HTMLی که پلاگین‌هایی مانند فهرست‌ساز مجموعه می‌سازند گریز داده می‌شوند.

رابط فروشگاه به افزونهٔ فروشگاه تعلق دارد: فهرست مجموعه فقط وقتی `wg-commerce` فعال است و فقط برای صفحه‌های محصول، قیمت و پیوند «همین حالا بخرید» را نشان می‌دهد.

### زبان، جهت و مقدارهای محلی

هر قالب `site_language`، `site_direction` (`rtl`/`ltr`)، `site_locale`،
`site_digits`، `site_calendar` و `site_currency_display` را از `site.*` در
`config.yaml` می‌گیرد. پوسته‌ها باید:

- در `layouts/base.html` بنویسند `<html lang="{{ site_language }}" dir="{{ site_direction }}">`؛
- به‌جای `left`/`right` از ویژگی‌های منطقی CSS (`padding-inline-start`،
  `border-inline-start`، `inset-inline-end`، `text-align: end`،
  `float: inline-start`) استفاده کنند تا همان سبک راست‌به‌چپ هم کار کند. یک
  آزمون با ویژگی‌های فیزیکی `left`/`right` در `themes/*/styles` شکست می‌خورد؛
- مقدارها را به‌جای چاپ خام با تگ‌های داخلی قالب‌بندی کنند:

| تگ / فیلتر | سایت فارسی (`language: fa`) | سایت انگلیسی |
| --- | --- | --- |
| `{% format_date page_date %}` | `۱۲ آذر ۱۴۰۵` یا `۱۲ آذر ۱۴۰۵، ۱۴:۰۵:۳۰` | `3 December 2026` یا با ساعت |
| `<time datetime="{{ page_date\|iso_date }}">` | `2026-12-03` یا `2026-12-03T14:05:30` | همان |
| `{% format_money page_price page_currency %}` | `۳٬۲۹۰٬۰۰۰ ریال` (IRR به ریال نشان داده می‌شود؛ `currency_display: toman` اختیاری است) | `IRR 3,290,000` |
| `{% format_number value %}` | `۱٬۲۳۴` | `1,234` |
| `{% localize_digits value %}` | `۱۴۰۵` | `1405` |
| `{{ value\|persian_digits }}`، `{{ value\|latin_digits }}` | همیشه تبدیل می‌کنند | |
| `{{ page_date\|jalali }}`، `{{ page_date\|jalali:"en" }}` | `۱۲ آذر ۱۴۰۵`، `12 Azar 1405` | |

صفحه‌های محصول `page_price` و `page_compare_price` خام را برای
`format_money` می‌گیرند؛ `page_price_display` برای پوسته‌های قدیمی‌تر نگه
داشته شده است. این کلیدها (و `page_currency`، `page_availability_label`)
را افزونهٔ `wg-commerce` می‌افزاید، نه `wg-core`: در سایتی بدون فروشگاه این‌ها
در بافت نیستند، پس آن‌ها را با `{% if page_price %}` محافظت کنید.

### تگ‌های سئو

با افزونهٔ فعال `wg-seo`، متغیر `seo_head` تگ‌های `<title>`، توضیح متا،
پیوند canonical، Open Graph، Twitter، hreflang و JSON-LD صفحه را (از پیش
گریزداده‌شده) دارد و `seo` همان داده را به‌صورت دیکشنری دارد. آن را در
`layouts/base.html` چاپ کنید و برای سایت‌های بدون این افزونه یک بازگشت نگه دارید:

```django
{% if seo_head %}{{ seo_head|safe }}
{% else %}<title>{{ page_title }}</title>
<meta name="description" content="{{ page_description }}">
<link rel="canonical" href="{{ page_url }}">
{% endif %}
```

### فهرست‌ها، برچسب‌ها و خوراک‌ها

- `layouts/base.html` باید پیوندهای خوراک را در `<head>` چاپ کند:
  `{% for feed in feed_links %}<link rel="alternate" type="{{ feed.type }}" href="{{ feed.href }}" title="{{ feed.title }}">{% endfor %}`.
- چیدمان‌های document متغیرهای `page_tag_links` و `page_category_links`
  (`[{name, url}]`) را برای پیوند به صفحه‌های برچسب و دسته می‌گیرند.
- صفحه‌های صفحه‌بندی‌شدهٔ مجموعه، برچسب و دسته فهرست صفحه و یک
  `<nav class="pagination">` (با پیوندهای `rel="prev"`/`rel="next"`) را در
  `content` می‌گذارند؛ متغیر بافت `pagination`
  (`{number, total, prev_url, next_url, urls}`) برای markup سفارشی هست.
  صفحه‌های برچسب و دسته از چیدمان `collection` استفاده می‌کنند.

### رشته‌های ترجمه‌پذیر

پوسته‌ها نباید متن رابط را مستقیم در کد بنویسند. هر برچسب را در
`locales/en.json` و `locales/fa.json` کنار `theme.yaml` بگذارید (شیءهای تخت
`{"key": "text"}` با کلیدهای یکسان) و با تگ `t` چاپ کنید:

```django
<p class="hero__label">{% t "hero.label" %}</p>
<nav aria-label="{% t "nav.primary" %}">...</nav>
{% t "grid.item" number=forloop.counter %}   {# "Module {number}" -> "ماژول ۲" #}
{% t "commerce.buy_now" as buy_label %}
```

کلیدهای مشترک همهٔ پوسته‌ها (`nav.primary`، `page.not_found`،
`page.return_home`، `footer.generated_with`، `commerce.*`) از کاتالوگ خود wg
(`packages/wg-core/core/locales/`) می‌آیند، پس پوسته فقط کلیدهای خودش را
می‌افزاید. جست‌وجو به این ترتیب است: زبان سایت -> زبان اصلی -> انگلیسی ->
خود کلید. عددهایی که به `t` داده می‌شوند با رقم‌های سایت نوشته می‌شوند.
خروجی گریز داده می‌شود. مجموعهٔ آزمون وقتی قالب پوسته متن رابط ثابت یا
کلیدی داشته باشد که در `en.json` یا `fa.json` نیست شکست می‌خورد.

## کادر جست‌وجو

وقتی `search.enabled` روشن باشد (پیش‌فرض)، context هر صفحه `search_box`
دارد: نشانه‌گذاری island جست‌وجو که از پیش escape شده است. آن را یک بار در
هر صفحه، معمولاً در سرصفحه، بگذارید:

```django
{% if search_box %}{{ search_box|safe }}{% endif %}
```

همین خط در پوستهٔ Jinja هم کار می‌کند. island تا اجرای اسکریپتش پنهان است،
برچسب دیدنی دارد، شمار نتیجه‌ها را در یک ناحیهٔ زنده (live region) اعلام
می‌کند و از `currentColor` استفاده می‌کند تا رنگ‌های پوسته را دنبال کند؛ با
کلاس‌های `.wg-search` می‌توانید ظاهرش را تغییر دهید.

## صفحه‌های باریک و بزرگ‌نمایی

هر پوستهٔ همراه باید در ۳۲۰ پیکسل CSS (پنجرهٔ ۱۲۸۰ پیکسلی با بزرگ‌نمایی
۴۰۰٪) بدون اسکرول افقی جابه‌جا شود، مگر درون بلوک‌های کد و جدول‌ها
(WCAG 1.4.10). پوسته‌های همراه این عادت‌ها را مشترک دارند و
`tests/test_theme_responsive.py` آن‌ها را برای همهٔ پوسته‌ها می‌سنجد:

- متای viewport (`width=device-width, initial-scale=1`) را در
  `layouts/base.html` نگه دارید؛
- سرصفحه را در صفحه‌های باریک با یک چک‌باکس و یک برچسب (بدون جاوااسکریپت)
  جمع کنید: چک‌باکس اول می‌آید، برچسب `{% t "nav.menu" %}` را می‌خواند
  (Menu / منو) و ناوبری و جست‌وجو در پنلی هستند که `:checked ~ …` آن را باز
  می‌کند. با `:focus-visible` روی برچسب حلقهٔ تمرکز نشان دهید و در صفحه‌های
  پهن پنل را `display: contents` نگه دارید؛
- شبکه‌ها را `minmax(min(220px, 100%), 1fr)` و ستون‌های تک را
  `minmax(0, 1fr)` بنویسید، نه یک `1fr` خالی، تا یک واژهٔ بلند صفحه را پهن
  نکند؛
- بگذارید واژه‌ها و نشانی‌های بلند بشکنند (`overflow-wrap: anywhere` روی
  `main`)، تصویرها را با `max-inline-size: 100%` کوچک کنید و `pre` و `table`
  را درون جعبهٔ خودشان اسکرول‌پذیر کنید (برای جدول `display: block;
  overflow-x: auto`)؛
- از ویژگی‌های منطقی استفاده کنید تا صفحه‌های فارسی (راست‌به‌چپ) آینه شوند؛
- سرصفحهٔ چسبان در نمایه‌های کوتاه به `position: static` برمی‌گردد
  (`@media (max-height: 30rem)`) چون در بزرگ‌نمایی ۴۰۰٪ پنجره فقط ۲۰۰ پیکسل
  ارتفاع دارد.

## رنگ‌آمیزی کد

ساخت خودش رنگ‌های کد را می‌نویسد (`assets/wg/highlight/highlight.css`، محدود به
`.codehilite`) و فایل را به فهرست `stylesheets` می‌افزاید؛ پس پوسته باید در
`layouts/base.html` همچنان روی `stylesheets` حلقه بزند و رنگ‌های کد خودش را
نیاورد. سبک‌های پیش‌فرض Pygments را در `theme.yaml` اعلام کنید؛
`markdown.highlight` در `config.yaml` سایت بر آن‌ها برتری دارد:

```yaml
highlight:
  style: default       # for light backgrounds
  dark_style: one-dark # for dark backgrounds
```

ساخت یکی را با روشنایی `colors.bg` نهایی برمی‌گزیند. هر دو نام باید سبک
Pygments باشند (یک آزمون همهٔ پوسته‌های همراه را می‌سنجد).

## فایل‌های ایستا

`assets/` پوسته در خروجی نهایی ساخت کپی می‌شود.
در قالب‌ها از نشانی‌های نسبی استفاده کنید و فایل‌های ایستا را با ابزارهای `static` یا `asset` پوستهٔ فعال بیاورید.

## آزمودن پوسته

- نام پوسته را در `config.yaml` تنظیم کنید
- `wg build` را اجرا کنید
- مطمئن شوید صفحه‌های رندرشده از قالب‌های مورد انتظار پوسته استفاده می‌کنند
- مطمئن شوید جایگزینی‌های `site-theme/` در صورت وجود اعمال می‌شوند

## دسترس‌پذیری

همهٔ پوسته‌های همراه و استودیو این قواعد را رعایت می‌کنند و یک پوستهٔ
تازه هم باید رعایت کند:

- `<html lang="{{ site_language }}" dir="{{ site_direction }}">` تا صفحه‌های
  فارسی `lang="fa" dir="rtl"` باشند؛ از ویژگی‌های منطقی CSS استفاده کنید
  (`margin-inline-start` به جای `margin-left`).
- نخستین پیوند درون `<body>` پیوند «رفتن به محتوا» به
  `<main id="main-content">` است؛ صفحه یک `<header>`، یک `<main>` و یک
  `<footer>` دارد و هر `<nav>` یک `aria-label` دارد. پیوند ناوبری صفحهٔ
  فعلی `aria-current="page"` دارد.
- چیدمان عنوان صفحه را به عنوان تنها `<h1>` چاپ می‌کند. ساخت، `# عنوان`
  Markdown را که همان عنوان را تکرار کند حذف می‌کند و باقی سرفصل‌های متن را
  یک سطح پایین می‌برد، پس متن از `<h2>` شروع می‌شود.
- تصویرها `alt` دارند (برای تصویر تزئینی خالی)، کنترل‌های فرم `<label>`
  دارند، پیوندها و دکمه‌ها متن یا `aria-label` دارند و هیچ `tabindex`ی
  بزرگ‌تر از `0` نیست.
- متن، متن کم‌رنگ و پیوندها روی رنگ‌های پس‌زمینه و سطح دست‌کم کنتراست
  4.5:1 دارند؛ خط دور فوکوس (`:focus-visible`) دیده می‌شود و دست‌کم 3:1
  کنتراست دارد؛ با `prefers-reduced-motion` حرکت‌ها متوقف می‌شوند.

یک سایت ساخته‌شده را خودکار بررسی کنید (با کد 1 خارج می‌شود و مشکل‌ها را
فهرست می‌کند):

```bash
python scripts/check_accessibility.py output/
```

این اسکریپت جای امتحان صفحه‌ها با صفحه‌کلید و صفحه‌خوان را نمی‌گیرد.
