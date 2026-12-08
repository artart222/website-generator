# راهنمای توسعه‌دهنده

[English](DEVELOPER_GUIDE.md)

این راهنما توضیح می‌دهد کد کنونی چطور کار می‌کند، نقاط گسترش کجا هستند و کدام مسیرهای سازگاری قدیمی هنوز وجود دارند.

## نمای کلی

تولیدکننده یک سامانهٔ زمان ساخت است. محتوای منبع را می‌خواند، پردازشگرها و پلاگین‌ها را اعمال می‌کند، با قالب‌های جنگو رندر می‌کند، در صورت نیاز خروجی JSON و فایل‌های frontend می‌سازد و سایت نهایی را در `output/` می‌نویسد.

قابلیت‌های اصلی:

1. محتوای فایل‌محور در `source/`
2. مسیریابی آگاه از مجموعه‌ها
3. مانیفست پوسته به‌همراه جایگزینی در سطح پروژه
4. hookهای پلاگین در سراسر چرخهٔ ساخت
5. خروجی JSON اختیاری
6. ساخت Tailwind اختیاری
7. مقصدهای frontend: بستهٔ جزیره‌ها، یا frontendی که خودتان ساخته‌اید

## نقشهٔ مخزن

کد یک **monorepo** از بسته‌های پایتونِ قابل نصب زیر `packages/` است:

| بسته | مسیر | نقش |
|---------|------|------|
| `wg-contracts` | `packages/wg-contracts/` | درگاه‌های (port) مشترک، انواع آداپتور، `BaseExtension`، محدودیت ورود |
| `wg-themes` | `packages/wg-themes/` | پوسته‌های همراه |
| `wg-core` | `packages/wg-core/` | خط لولهٔ ساخت سایت استاتیک، پیکربندی، پوسته‌ها، پلاگین‌ها |
| `wg-commerce` | `packages/wg-commerce/` | افزونهٔ فروشگاه (بلوک‌ها، رابط پرداخت) |
| `wg-runtime` | `packages/wg-runtime/` | runtime فروشگاه با جنگو |
| `wg-studio` | `packages/wg-studio/` | پنل وب (استودیو) |

نصب برای توسعه: `python scripts/install_editable.py` (یا هر بستهٔ `packages/*` را پیش از ریشهٔ مخزن با `pip install -e` نصب کنید).

بخش‌های کلیدی مخزن:

1. `cli.py`
   نقطهٔ ورود اصلی خط فرمان `wg` (بستهٔ فراگیر ریشه)

2. `packages/wg-core/core/`
   بارگذاری پیکربندی، هماهنگی پروژه، مسیریابی، مدیریت پوسته، مدل سایت و مدل صفحه

3. `packages/wg-core/processor/`
   پردازشگرهای محتوا به‌همراه ابزار ساخت Tailwind

4. `packages/wg-core/engines/`
   انتزاع موتور قالب و پیاده‌سازی جنگو

5. `packages/wg-core/plugins/`
   کلاس پایهٔ پلاگین و پلاگین‌های داخلی

6. `themes/`
   پوسته‌های بسته‌بندی‌شده با مانیفست، چیدمان، بلوک، partial، سبک و فایل‌های ایستا

7. `site-theme/`
   جایگزینی‌های محلی پروژه که بر فایل‌های پوستهٔ بسته‌بندی‌شده مقدم‌اند

8. `source/`
   محتوا و دادهٔ منبع

9. `tests/`
   آزمون‌های نرمال‌سازی پیکربندی، مجموعه‌ها، سامانهٔ پوسته، رفتار خط فرمان و ابزارهای frontend

## نقاط ورود

نقطهٔ ورود ترجیحی خط فرمان است:

```bash
wg build
wg serve --build-first
wg watch
```

نقطهٔ ورود اسکریپت در `pyproject.toml` تعریف شده است:

```toml
[project.scripts]
wg = "cli:main"
```

فایل‌های اجرایی دیگری که هنوز هستند:

1. `main.py`
   پوشش نازک ساخت که `config.yaml` را بارگذاری و `Project.build()` را اجرا می‌کند

2. `dev.py`
   اسکریپت کمکی قدیمی‌تر که پوشهٔ خروجی را پاک می‌کند، `main.py` را صدا می‌زند و نتیجه را سرو می‌کند

این فایل‌ها هنوز کار می‌کنند، ولی رابط عمومی کنونی خط فرمان است.

## مدل پیکربندی

قالب عمومی کنونی پیکربندی ساختار تودرتوی نسخهٔ ۱ است:

1. `site`
2. `content`
3. `theme`
4. `build`
5. `extensions`
6. `experimental`

`core/config.py` مسئول این‌هاست:

1. بارگذاری YAML
2. ادغام پیش‌فرض‌ها در یک ساختار تودرتوی نسخهٔ ۲
3. لنگر انداختن مسیرهای نسبی به پوشهٔ فایل پیکربندی (`config.project_root`)
4. برانگیختن `ConfigError` برای فایل ناموجود یا YAML نادرست (بدون بازگشت بی‌صدا به پیش‌فرض)

دسترسی به پیکربندی:

1. از مسیرهای نقطه‌دار استفاده کنید: `config.get("build.output_directory")`
2. کلیدهای تخت قدیمی و نام‌های مستعار سازگاری در نسخهٔ ۲ **پشتیبانی نمی‌شوند**

## hookهای پلاگین

پلاگین‌ها از `BasePlugin` ارث می‌برند و hookهای چرخهٔ عمر را با `**kwargs` بازنویسی می‌کنند. کلیدهای رایج:

| Hook | kwargs معمول |
|------|----------------|
| `before_build`, `after_build` | `site`, `config`, `fs_manager` |
| `after_pages_discovered`, `after_collections_loaded` | `site`, `config`, `fs_manager` |
| `before_page_rendered`, `modify_context` | `site`, `config`, `fs_manager`, `page` |

hookها عمداً بدون نوع می‌مانند تا نویسندگان پلاگین بتوانند بافت بی‌استفاده را نادیده بگیرند.

## احراز هویت runtime

runtime فروشگاه جنگو از JWT (با `djangorestframework-simplejwt`) استفاده می‌کند:

- `POST /token/obtain/` — گرفتن توکن‌های access و refresh (با اطلاعات کاربر کارمند)
- `POST /token/refresh/` — تازه کردن توکن access
- `GET /staff/orders` — فهرست سفارش‌ها فقط برای کارمندان (نیازمند `Authorization: Bearer <access>`)

endpointهای ویترین عمومی می‌مانند (`AllowAny`): پرداخت، بازگشت از درگاه، snapshot کاتالوگ و وضعیت عمومی سفارش با شناسهٔ سفارش.

## راهنماهای پشتیبان

مستندات بیشتر مخزن در پوشهٔ `docs/` است:

- `docs/user/MIGRATION_GUIDE.fa.md`
- `docs/developer/EXTENSION_AUTHOR_GUIDE.fa.md`
- `docs/developer/THEME_AUTHOR_GUIDE.fa.md`
- `docs/developer/RUNTIME_INTEGRATION_GUIDE.fa.md`
- `docs/developer/RELEASE_CHECKLIST.fa.md`

## چرخهٔ ساخت

هماهنگی اصلی در `core/project.py` انجام می‌شود.

`Project.__init__`:

1. پیکربندی را نگه می‌دارد
2. `FileSystemManager`، `Site`، `Router`، `ThemeManager` و `PluginManager` را می‌سازد
3. پلاگین‌های پیکربندی‌شده را بارگذاری می‌کند
4. `after_config_loaded` را اجرا می‌کند
5. موتور قالب را با پوشه‌های قالب پوستهٔ فعال می‌سازد

`Project.build` خط لوله را به این ترتیب اجرا می‌کند:

1. `before_build`
2. `_discover_and_load_pages`
3. `_load_site_data`
4. `_assign_routes`
5. `after_collections_loaded`
6. `after_pages_discovered`
7. دوباره `_assign_routes` تا صفحه‌های ساخته‌شده مسیر رسمی بگیرند
8. `after_routes_built`
9. `_render_pages`
10. `_export_json_data`
11. `build_frontend_targets`
12. `_build_tailwind`
13. `_copy_assets`
14. `after_build`

این ترتیب مهم است. برای نمونه:

1. صفحه‌های فهرست مجموعه پیش از دومین تخصیص مسیر ساخته می‌شوند
2. خروجی JSON پیش از ساخت مقصدهای frontend اجرا می‌شود تا یک frontend سفارشی بتواند JSON خروجی را بخواند
3. فایل‌های ایستای پوسته در `_copy_assets`، پس از پایان رندر صفحه‌ها، آماده می‌شوند

## پردازش محتوا

پردازشگرهای محتوا در `processor/factory.py` ساخته می‌شوند.

نگاشت کنونی پردازشگرها:

1. `.md` -> `MarkdownProcessor`

افزونه‌های پیش‌فرض Markdown:

1. `extra`
2. `meta`
3. `codehilite`

`MarkdownProcessor` همچنین front matter به زبان YAML را که میان نشانه‌های `---` پیش از متن Markdown آمده پشتیبانی می‌کند.

نتیجهٔ تجزیه این‌ها می‌شود:

1. `Page.processed_content`
2. `Page.metadata`
3. ویژگی‌های مشتق‌شدهٔ `Page` مانند `title`، `slug`، `page_type`، `layout`، `blocks` و `draft`

## کشف، مجموعه‌ها و مسیریابی

وقتی `content.collections` پیکربندی شده باشد، کشف محتوا مجموعه‌محور است.

برای هر مجموعه:

1. `path` پیکربندی‌شده به‌صورت بازگشتی پیمایش می‌شود
2. پسوندهای پشتیبانی‌شده تطبیق داده می‌شوند
3. یک `Page` ساخته و با پردازشگر درست بارگذاری می‌شود
4. پیش‌فرض‌های مجموعه اعمال می‌شوند
5. صفحه‌های پیش‌نویس نادیده گرفته می‌شوند
6. صفحه به `Site` افزوده می‌شود

اگر مجموعه‌ای پیکربندی نشده باشد، پروژه به `content.source_directory` برمی‌گردد.

قواعد مسیریابی از `core/router.py` می‌آیند:

1. صفحهٔ اصلی در `output/index.html` رندر می‌شود
2. صفحهٔ ۴۰۴ در `output/404.html` رندر می‌شود
3. فهرست‌های مجموعه در `index.output_path` پیکربندی‌شده یا `/<prefix>/index.html` رندر می‌شوند
4. محتوای عادی در `/<route.prefix>/<slug>/index.html` رندر می‌شود

نشانی‌های عمومی از مسیرهای خروجی به دست می‌آیند و `site.base_url` برای ساخت نشانی‌های مطلق به کار می‌رود.

## مدل صفحه و بافت قالب

`core/page.py` هم فرادادهٔ منبع و هم وضعیت مشتق‌شدهٔ ساخت را نگه می‌دارد.

ویژگی‌های مهم صفحه:

1. `title`
2. `slug`
3. `page_type`
4. `summary`
5. `description`
6. `date`
7. `draft`
8. `collection`
9. `layout`
10. `blocks`
11. `output_path`
12. `root_rel_url`
13. `abs_url`

قالب‌ها بافتی را می‌گیرند که `Project._build_page_context` و `Page.get_context` گرد می‌آورند.

`PageContextBuilder` (`core/rendering.py`) بخش‌هایی را که برای همهٔ صفحه‌ها
یکسان‌اند (سبک‌ها و توکن‌های پوسته، بافت frontend، runtime و افزونه‌ها،
تنظیمات محلی، مترجم، پیوندهای خوراک) یک بار در هر دور رندر محاسبه و در
بافت هر صفحه کپی می‌کند. `RuntimeManager.get_context()` بی‌اثر جانبی است؛
`runtime/manifest.json` و `public-config.json` در هر ساخت یک بار با
`RuntimeManager.emit_manifest()` (مرحلهٔ `emit_runtime_manifest`) نوشته
می‌شوند. کشف محتوا در هر ساخت برای هر نوع فایل یک پردازشگر را بازاستفاده
می‌کند و فایل‌های مجموعه را به ترتیب مرتب‌شده می‌خواند.

کلیدهای مهم قالب:

1. `content`
2. `rendered_blocks`
3. `page_title`
4. `page_summary`
5. `page_description`
6. `page_keywords`
7. `page_authors`
8. `page_tags`
9. `page_categories`
10. `page_date`
11. `page_url`
12. `page_image`
13. `page_type`
14. `page_layout`
15. `page_layout_options`
16. `page_blocks`
17. `page_meta`
18. `page`
19. `site`
20. `site_data`
21. `navigation_items`
22. `stylesheets`
23. `scripts`
24. `collection`
25. `collection_config`
26. `theme`
27. `theme_manifest`
28. `theme_settings`
29. `theme_tokens`
30. `theme_component_presets`

پلاگین‌ها می‌توانند بافت را با `modify_context` یا `modify_template_context` بیشتر تغییر دهند.

## مدل سایت و ناوبری

`core/site.py` این‌ها را نگه می‌دارد:

1. فرادادهٔ سایت
2. همهٔ صفحه‌ها در حافظه
3. داده‌های ساخت‌یافتهٔ بارگذاری‌شده
4. موارد ناوبری

موارد ناوبری از `site.navigation` ساخته می‌شوند.

ترتیب حل هر مورد:

1. `url`
2. `collection_index`
3. `type`
4. `collection`

`populate_header()` یک فهرست سادهٔ HTML می‌سازد، ولی پوسته‌ها معمولاً مستقیم `navigation_items` را مصرف می‌کنند.

## سامانهٔ پوسته

`core/theme_manager.py` بخش مرکزی بارگذاری پوسته و پشتیبانی رندر است.

ورودی‌های پوسته:

1. مانیفست پوستهٔ بسته‌بندی‌شده در `themes/<name>/theme.yaml`
2. تنظیمات پوستهٔ سطح پروژه در `theme.settings.yaml`
3. جایگزینی‌های محلی پروژه در `site-theme/`

اولویت پوشه‌های قالب پوسته:

1. `site-theme/`
2. `themes/<active-theme>/`
3. هر `build.template_dirs`
4. بازگشت قدیمی به `templates/<active-theme>/`

مسئولیت‌های پوسته:

1. بارگذاری مانیفست و تنظیمات پروژه
2. یافتن چیدمان‌هایی مانند `document`، `collection` و `not_found`
3. ادغام توکن‌های پوسته و پیش‌تنظیم‌های انتخاب‌شده
4. رندر قالب‌های بلوک
5. ساخت `theme.css` از توکن‌های ادغام‌شده
6. کپی فایل‌های ایستای بسته‌بندی‌شده و جایگزین‌های پروژه در `output/`

خروجی ساخته‌شدهٔ پوسته شامل این‌هاست:

1. `output/styles/theme-base.css`
2. `output/styles/theme.css`
3. `output/styles/theme-overrides.css` وقتی `site-theme/styles/overrides.css` وجود دارد

یادداشت قدیمی:

`templates/<theme>/` هنوز به‌عنوان بازگشت پشتیبانی می‌شود. پس پوشهٔ قدیمی templates یک مسیر سازگاری است، نه زیرسامانه‌ای کاملاً مرده.

## پلاگین‌ها

پلاگین‌های داخلی با پیمایش `plugins/*.py` و import ماژول‌ها کشف می‌شوند و فقط کلاس‌هایی نمونه‌سازی می‌شوند که نامشان در `extensions.enabled` آمده است (ارجاعی به شکل `module:Class` پلاگین را از هر جایی بارگذاری می‌کند).

ترتیب پلاگین‌ها همان ترتیب فهرست در پیکربندی است.

متدهای hook پشتیبانی‌شده:

1. `after_config_loaded`
2. `before_build`
3. `after_collections_loaded`
4. `before_page_parsed`
5. `after_page_parsed`
6. `after_document_loaded`
7. `after_pages_discovered`
8. `after_routes_built`
9. `before_page_rendered`
10. `after_page_rendered`
11. `after_build`
12. `modify_context`
13. `modify_template_context`
14. `inject_css`
15. `inject_js`
16. `collection_card` (گردآوری): `{"meta": html, "actions": html}` را برگردانید تا
    نشان یا دکمه‌ای به کارت صفحه در فهرست‌های مجموعه، برچسب و دسته افزوده شود
    (پلاگین `wg-commerce` قیمت و «همین حالا بخرید» را این‌طور می‌افزاید)
17. `load_collection_entries` (گردآوری): برای مجموعه‌ای بدون فایل (مانند
    `type: runtime_catalog`)، فهرستی از دیکشنری‌های فرادادهٔ صفحه را که از
    `snapshot` (آنچه `CatalogSourcePort` گرفته) ساخته شده برگردانید، یا اگر
    مجموعه مال شما نیست `None`

یادداشت‌های رفتاری:

1. `run_hook` hookها را اجرا و شکست‌ها را پس از ثبت در لاگ نادیده می‌گیرد
2. `run_hook_collect` مقدارهای غیر `None` را به ترتیب پلاگین‌ها گرد می‌آورد
3. BasePlugin hookهای پشتیبانی‌شده را خودکار با لاگ و اعتبارسنجی آرگومان می‌پوشاند

پلاگین‌های داخلی مهم:

1. `CollectionIndexerPlugin`
   صفحه‌های فهرست مجموعه را می‌سازد

2. `SpecialPagesPlugin`
   مسیرهای ویژه مانند صفحهٔ اصلی را تنظیم می‌کند

3. `PageKeyWordExtractor`
   فرادادهٔ کلیدواژه می‌افزاید

4. `SitemapPlugin`
   نقشهٔ سایت می‌سازد

5. `FrontendCustomizer`
   پلاگین نمونهٔ کوچک: `body_class` و `container_class` را به بافت قالب
   می‌افزاید و CSS/JS اضافی را از `theme.customizer` (یا
   `frontend.customizer`) در `config.yaml` تزریق می‌کند

## صفحه‌های فهرست مجموعه

روش ترجیحی کنونی `CollectionIndexerPlugin` است.

نمونه:

```yaml
content:
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route:
        prefix: blog
      index:
        enabled: true
        layout: collection
        output_path: blog/index.html
        title: Blog
```

پلاگین یک `Page` ساختگی با این ویژگی‌ها می‌سازد:

1. `is_generated = True`
2. `is_collection_index = True`
3. `collection = <name>`
4. `page_type = <name>-index`

این پلاگین از صفحه‌های مجموعه یک فهرست سادهٔ HTML می‌سازد و می‌گذارد پوستهٔ فعال آن صفحه را با چیدمان عادی مجموعه رندر کند.

## بارگذاری دادهٔ ساخت‌یافته

`Project._load_site_data()` در `content.data_dir` به دنبال این‌ها می‌گردد:

1. `.json`
2. `.yaml`
3. `.yml`

فایل‌ها بر پایهٔ مسیر نسبی‌شان زیر پوشهٔ داده در دیکشنری تودرتوی `site.data` بارگذاری می‌شوند.

نمونه:

```text
source/data/products/widget.yaml
```

این می‌شود:

```python
site.data["products"]["widget"]
```

## خروجی JSON

`Project._export_json_data()` وقتی `experimental.export_data.enabled` درست باشد JSON می‌نویسد.

خروجی‌ها:

1. `site.json`
2. یک فایل JSON برای هر صفحهٔ رندرشده

دادهٔ هر صفحه شامل این‌هاست:

1. `title`
2. `slug`
3. `type`
4. `collection`
5. `abs_url`
6. `root_rel_url`
7. `metadata`
8. `content_html`
9. `blocks`
10. `layout`

اگر `include_collections` تنظیم شده باشد، خروجی فقط به همان مجموعه‌ها محدود می‌شود.

## ساخت Tailwind

`processor/tailwind_processor.py` کار Tailwind را انجام می‌دهد.

وقتی فعال باشد، `experimental.tailwind` را می‌خواند و تا اجازه ندهید چیزی
دانلود نمی‌کند:

1. `binary`: مسیر خط فرمان مستقل Tailwind که در پروژه نگه داشته می‌شود
   (یک فایل اجرایی از صفحهٔ انتشارهای Tailwind، مثلاً `./bin/tailwindcss`)
2. وگرنه `tailwindcss` روی PATH
3. وگرنه `npx tailwindcss`، فقط با `allow_npx: true` (npx ممکن است هنگام ساخت
   بسته‌هایی را از رجیستری npm بگیرد)
4. بدون خط فرمان، فایل `output` ازپیش‌ساخته‌ای که در پروژه commit شده همان‌طور
   استفاده می‌شود (با هشدار)؛ اگر آن فایل هم نباشد، ساخت با همین راهنما
   شکست می‌خورد

دستور `<cli> [-c <config>] -i <input> -o <output> [--minify]` را اجرا می‌کند؛
`-c` فقط وقتی فایل پیکربندی وجود دارد داده می‌شود (Tailwind v4 به آن نیازی ندارد).

مسیر پیش‌فرض خروجی `styles/tailwind.css` است که بعداً در مرحلهٔ عادی کپی فایل‌های ایستا به سایت ساخته‌شده کپی می‌شود.

## مقصدهای frontend و frontend دلخواه

`core/frontend_manager.py` ورودی‌های `frontend.targets` را می‌سازد. دو نوع داخلی وجود دارد:

1. `static_islands_bundle` فایل `wg-islands.js` را می‌نویسد؛ runtime جاوااسکریپت ساده برای جزیره‌های frontend (جست‌وجو، و جزیره‌های فروشگاه از `wg-commerce`). به Node.js نیاز ندارد.
2. `custom_framework_target` پوشه‌ای از فایل‌های از پیش ساخته‌شده (`source_dir`) را در `output/<export_subdir>/` کپی می‌کند.

افزونه‌ها می‌توانند با `register_frontend_targets` نوع‌های دیگری از مقصد ثبت کنند.

برنامهٔ React/Next.js همراه و مقصد `spa_subtree` آن (`framework: next_static_export`) حذف و در شاخهٔ `archive/react-app` بایگانی شده‌اند. پیکربندی قدیمی که هنوز `experimental.react` یا ورودی `spa_subtree` در `frontend.targets` دارد بارگذاری می‌شود: ساخت هشداری ثبت می‌کند که به خروجی JSON به‌همراه `custom_framework_target` ارجاع می‌دهد و بقیهٔ سایت را می‌سازد.

برای استفاده از frontend دلخواه، `experimental.export_data` را فعال کنید تا ساخت `site.json` و یک `page.json` برای هر صفحه را بنویسد، frontend را با ابزارهای خودش بسازید و نتیجه را با `custom_framework_target` کپی کنید. این کار frontend جدا را به همان قرارداد JSON ساخته‌شده در زمان ساخت که بقیهٔ سامانه استفاده می‌کند وفادار نگه می‌دارد.

## کپی فایل‌های ایستا

کپی فایل‌های ایستا در اواخر ساخت انجام می‌شود.

`Project._copy_assets()`:

1. `ThemeManager.prepare_theme_output()` را صدا می‌زند
2. مطمئن می‌شود `./styles` در فهرست کپی هست
3. هر پوشهٔ فایل ایستای پیکربندی‌شده را در `output/<dir-name>/` کپی می‌کند

یعنی:

1. فایل‌های `styles/` زیر `/styles/...` در دسترس می‌شوند
2. فایل‌های `source/assets/` زیر `/assets/...` در دسترس می‌شوند
3. فایل‌های ایستای پوسته هم ممکن است `/assets/...` را پر کنند

## توسعهٔ محلی

دستورهای محلی ترجیحی:

```bash
wg build
wg serve --build-first
wg watch
pytest
python scripts/audit_dependencies.py
```

هنوز می‌توانید از این‌ها هم استفاده کنید:

```bash
python cli.py build
python main.py
```

ولی مستندات و نمونه‌های تازه باید `wg` را ترجیح دهند.

## پنل مدیریت runtime و نقش‌ها

runtime جنگو عمداً یک پنل مدیریت سادهٔ اولیه در `/admin/` دارد.

نقش‌ها را راه‌اندازی کنید:

```bash
python wg_runtime/manage.py bootstrap_runtime_roles
```

انتساب اختیاری هنگام راه‌اندازی:

```bash
python wg_runtime/manage.py bootstrap_runtime_roles --assign-user <username> --assign-role support
```

نقش‌هایی که فرمان راه‌اندازی اکنون مدیریت می‌کند:

1. `admin`
2. `editor`
3. `merchandiser`
4. `support`

مرزهای سیاست کنونی:

1. `Product`، `ProductVariant`، `InventoryItem` و `MediaAsset` را نقش‌های مجاز می‌توانند ویرایش کنند.
2. `Order`، `PaymentAttempt` و `Refund` در پنل فقط قابل بررسی‌اند.
3. ویرایش موجودی در `InventoryItem` ردیف‌های `InventoryAdjustment` و مدخل‌های `AuditEvent` می‌سازد.
4. `AuditEvent` و `InventoryAdjustment` در پنل فقط‌خواندنی‌اند.

بارگذاری رسانه به‌طور پیش‌فرض از ذخیره‌سازی محلی جنگو استفاده می‌کند:

1. `RUNTIME_MEDIA_ROOT` مقدار `MEDIA_ROOT` را تعیین می‌کند.
2. `RUNTIME_MEDIA_URL` مقدار `MEDIA_URL` را تعیین می‌کند.

## نقاط گسترش

کارهای رایج گسترش در این‌جاها انجام می‌شود:

1. `processor/`
   افزودن پردازشگر برای قالب‌های منبع تازه

2. `engines/`
   افزودن موتور قالب تازه

3. `plugins/`
   افزودن hookهای زمان ساخت یا تزریق به بافت قالب

4. `themes/`
   افزودن یا تکامل بسته‌های پوسته

5. `site-theme/`
   جایگزینی یک پوستهٔ بسته‌بندی‌شده برای یک پروژه

6. `config.yaml`
   افزودن مجموعه، منبع داده یا قابلیت آزمایشی تازه

## یادداشت‌های قدیمی و مهاجرت

هنوز چند مسیر سازگاری در مخزن هست:

1. نام‌های مستعار پیکربندی `frontend.*` از پیکربندی نسخهٔ ۱ ساخته می‌شوند
2. `templates/<theme>/` هنوز منبع بازگشتی قالب است
3. `main.py` و `dev.py` هنوز به‌عنوان نقاط ورود قدیمی‌تر هستند

این‌ها در دوران مهاجرت مفیدند، ولی توسعهٔ تازه باید بر این‌ها متمرکز باشد:

1. `wg`
2. پیکربندی تودرتوی نسخهٔ ۱
3. پوسته‌های بسته‌بندی‌شده در `themes/`
4. جایگزینی‌های پروژه در `site-theme/`
5. فهرست‌های مجموعه‌محور با `CollectionIndexerPlugin`
