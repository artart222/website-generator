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

**موتور پیش‌فرض قالب‌های Django است** و برای سایتی که موتور دیگری انتخاب
نکند هیچ چیز تغییر نمی‌کند: همهٔ پوسته‌های همراه، قالب‌های فروشگاه و
پوسته‌ها، بازنویسی‌ها و بلوک‌های Django خودتان دقیقاً مثل قبل با Django
رندر می‌شوند، از جمله امکانات Django مثل `{% with %}`، `{% spaceless %}`
یا `{% if items|length > 2 %}`. بیلد پیش‌فرض اصلاً موتور Jinja را بارگذاری
نمی‌کند.

Jinja2 یک گزینهٔ **اختیاری** است:

```yaml
build:
  template_engine: jinja   # پیش‌فرض: django
```

Jinja2 همراه `wg-core` نصب می‌شود، پس همین تنظیم کافی است. هر پوسته در
`theme.yaml` موتوری را که برایش نوشته شده اعلام می‌کند (اگر چیزی نگوید
`engine: django`):

- پوسته‌ای که برای Jinja نوشته شده (`engine: jinja`) به
  `build.template_engine: jinja` نیاز دارد؛ موتور Django با خطای روشن
  متوقف می‌شود؛
- با `jinja`، قالب‌های نوشته‌شده برای Django تا وقتی فقط تگ‌هایی را به کار
  ببرند که پوسته‌های wg به کار می‌برند کار می‌کنند: موتور Jinja هنگام
  بارگذاری هر قالب، `{% t %}`، `{% relative_url %}` و دیگر تگ‌های wg،
  `{% load %}`، `forloop`، `|default:` و دیگر فیلترهای آرگومان‌دار،
  `{% cycle %}`، `{% empty %}` و `block.super` را به Jinja برمی‌گرداند. همهٔ
  پوسته‌های همراه با هر دو موتور HTML بایت به بایت یکسان می‌دهند (آزموده
  شده) و بازنویسی‌ها و بلوک‌های خودتان را می‌توانید به Jinja بنویسید؛
- قالب Django که چیز دیگری به کار ببرد، بیلد Jinja را با خطایی که نام فایل
  و شمارهٔ خط را می‌گوید متوقف می‌کند. یا با موتور پیش‌فرض بیلد کنید
  (`build.template_engine` را بردارید یا `django` بگذارید) یا آن قالب را
  به Jinja بازنویسی کنید.

## محتوای بیرونی (CMS)

یک مجموعه می‌تواند به جای یک پوشه از یک CMS بی‌سر یا هر API از نوع JSON
بیاید. به جای `path` به آن `source` بدهید:

```yaml
content:
  collections:
    news:
      source:
        type: json
        url: https://cms.example.com/api/posts   # or path: ./cms/posts.json
        items: data.posts                         # where the list is in the JSON
        fields: {id: uuid, title: headline, body: content, date: published}
        format: markdown                          # or html
        headers_env: {Authorization: CMS_AUTH}    # header -> environment variable
      route: {prefix: news}
      layout: document
```

هر مدخل مانند یک فایل Markdown به یک صفحه تبدیل می‌شود: `fields` کلیدهای
front matter (`id`، `title`، `body`، `slug`، `date`، `summary`، `tags`،
`author`، `draft` و ...) را به کلیدهای مدخل نگاشت می‌کند، مسیرهای نقطه‌دار
مثل `author.name` هم کار می‌کنند و `extra_fields: true` بقیهٔ کلیدها را هم
کپی می‌کند. `format: html` متن را همان‌طور که هست می‌گذارد، پس فقط با CMSی
که به آن اعتماد دارید از آن استفاده کنید. توکن‌ها هرگز در `config.yaml`
نمی‌آیند: `headers_env` نام متغیرهای محیطی را می‌دهد (این‌جا
`CMS_AUTH="Bearer ..."`). منبعی که خوانده نشود ساخت را متوقف می‌کند؛ با
`on_error: warn` سایت بدون آن مجموعه ساخته می‌شود. این مجموعه‌ها در CMS
ویرایش می‌شوند، پس استودیو آن‌ها را فهرست نمی‌کند؛ برای انتشار تغییرها
دوباره بسازید (مثلاً با یک webhook از CMS که `wg build` را اجرا می‌کند).
افزونه‌ها می‌توانند نوع‌های دیگری از منبع اضافه کنند (راهنمای نویسندگان
افزونه را ببینید).

## جست‌وجو

هر سایت یک کادر جست‌وجو در سرصفحه دارد. ساخت، فایل `search-index.json`
(عنوان، نشانی، خلاصه، برچسب‌ها و آغاز متن هر صفحه) و یک اسکریپت کوچک بدون
وابستگی می‌نویسد که در مرورگر در آن جست‌وجو می‌کند، پس روی هر میزبان ایستا و
زیر `base_path` هم کار می‌کند.

```yaml
search:
  enabled: true      # false removes the index, the script and the box
  text_chars: 1500   # how much of each page's text is indexed
```

برای کنار گذاشتن یک صفحه، `search: false` را به front matter آن بیفزایید؛
صفحه‌های دارای `noindex: true`، صفحهٔ 404، فهرست مجموعه‌ها و صفحه‌های برچسب
هیچ‌وقت نمایه نمی‌شوند. متن‌های کادر از کلیدهای `search.*` زبان سایت می‌آیند
و در `site.translations` قابل تغییرند.

### یکسان‌سازی جست‌وجو

جست‌وجو در مرورگر و سمت کاربر روی `search-index.json` انجام می‌شود و به
جاوااسکریپت نیاز دارد (کادر جست‌وجو تا زمان بارگذاری `search.js` پنهان
می‌ماند). پیش از تطبیق، هم عبارت جست‌وجو و هم متن نمایه‌شده با قوانین یکسانی در
پایتون (`packages/wg-core/core/search.py`) و جاوااسکریپت
(`packages/wg-core/core/static/search/search.js`) یکسان‌سازی می‌شوند:

- **NFKC و حروف کوچک**: متن ابتدا به شکل NFKC یونیکد و حروف کوچک تبدیل می‌شود.
- **حروف عربی و فارسی**: `ي` و `ى` به `ی`، `ك` به `ک`، `ة` و `ۀ` به `ه`،
  `أ`/`إ`/`آ`/`ٱ` به `ا` و `ؤ` به `و` تبدیل می‌شوند (بنابراین `مدرسة` با
  `مدرسه` و `أحمد` با `احمد` یکی است).
- **اعراب و کشیده**: حرکت‌ها (اعراب، الف کوچک بالایی) و کشیده (`ـ`) حذف
  می‌شوند (پس `كِتَابـ` با `کتاب` تطبیق دارد).
- **نیم‌فاصله و نشانه‌های جهت**: نیم‌فاصله (ZWNJ، کد U+200C)، ZWJ، فاصلهٔ
  نان‌شکن و نشانه‌های چپ‌به‌راست/راست‌به‌چپ به فاصله تبدیل و فاصله‌های پیاپی
  یکی می‌شوند؛ بنابراین `می‌شود` و `می شود` همدیگر را پیدا می‌کنند. جست‌وجوی
  سمت کاربر شکل فشرده‌ای را هم با حذف فاصلهٔ میان حروف فارسی/عربی (و کوتاه‌شدن
  واژهٔ مستقل `به` به `ب`) به‌عنوان تطبیق پشتیبان و مقید به ابتدای واژه
  نمایه می‌کند تا شکل‌های به‌هم‌چسبیده مانند `میشود`، `کتابها`، `کتابخانه` و
  `بموقع` با شکل‌های نیم‌فاصله‌دار و فاصله‌دار (`می‌شود`، `می شود`، `کتاب‌ها`،
  `کتاب ها`، `کتاب‌خانه`، `به‌موقع`، `به موقع`) در هر دو جهت تطبیق بخورند،
  بی‌آنکه تطبیق نادرست میان دو واژه رخ دهد (مثلاً `نام` با `این امروز` تطبیق نمی‌خورد).
- **رقم‌ها**: رقم‌های فارسی (`۰`–`۹`) و عربی (`٠`–`٩`) به رقم‌های ASCII
  (`0`–`9`) تبدیل می‌شوند، پس `كتاب ۱۴۰۳` صفحهٔ `کتاب 1403` را پیدا می‌کند.

## رنگ‌آمیزی کد

بلوک‌های کد Markdown هنگام ساخت با Pygments رنگ‌آمیزی می‌شوند. ساخت یک
شیوه‌نامه به نام `assets/wg/highlight/highlight.css` می‌نویسد که فقط به
`.codehilite` محدود است و همهٔ پوسته‌های همراه آن را پیوند می‌دهند (یک
`base.html` سفارشی فقط باید مثل پوسته‌های همراه روی `stylesheets` حلقه بزند).
با ساخت موازی و افزایشی، موتور Jinja و ساخت‌های استودیو کار می‌کند. سایت به
شیوه‌نامهٔ کد دست‌نویس نیاز ندارد.

```yaml
markdown:
  highlight:
    enabled: true          # false: no highlighting, no stylesheet, no link
    style: default         # Pygments style for light backgrounds
    dark_style: github-dark  # Pygments style for dark backgrounds
    line_numbers: false    # true numbers every code block
    appearance: ""         # light, dark or auto; empty = follow the theme
```

اگر `style` و `dark_style` را خالی بگذارید جفت پوسته به کار می‌رود. هر
پوستهٔ همراه جفت خود را در `theme.yaml` (بخش `highlight:`) اعلام می‌کند و هر
چه در `config.yaml` باشد بر آن برتری دارد:

| پوسته | `style` | `dark_style` |
| --- | --- | --- |
| `minimal-blog` | `default` | `one-dark` |
| `midnight-zine` | `friendly` | `dracula` |
| `editorial-ledger` | `solarized-light` | `solarized-dark` |
| `sunlit-notes` | `gruvbox-light` | `gruvbox-dark` |
| `docs-basic` | `default` | `github-dark` |

پوسته‌ها یک پالت دارند، پس ساخت `colors.bg` نهایی را می‌سنجد: پس‌زمینهٔ روشن
از `style` و پس‌زمینهٔ تیره از `dark_style` استفاده می‌کند. با
`appearance: auto` (یا پوسته‌ای که پالتش `appearance: auto` دارد) هر دو
نوشته می‌شوند؛ حالت تیره زیر `prefers-color-scheme: dark` و
`:root[data-theme="dark"]`. برای اجبار یکی، `appearance: light` یا `dark`
بگذارید. نام سبکی که Pygments نشناسد ساخت را با پیامی که نام‌های معتبر را
فهرست می‌کند متوقف می‌کند.

`line_numbers: true` همهٔ بلوک‌ها را شماره‌گذاری می‌کند. برای شماره‌گذاری یک
بلوک، حصار آن را به‌جای نام ساده زبان به شکل `{ .python linenums="1" }`
بنویسید. تغییر سبک، پوسته یا تنظیم، در ساخت افزایشی صفحه‌های اثرپذیر را دوباره
می‌سازد و خاموش کردن رنگ‌آمیزی شیوه‌نامهٔ قدیمی را پاک می‌کند.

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
