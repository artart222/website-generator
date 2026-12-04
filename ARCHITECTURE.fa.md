# معماری Website Generator (نسخهٔ ۱)

[English](ARCHITECTURE.md)

> **یادداشت:** این سند معماری نسخهٔ ۱ را شرح می‌دهد. پیاده‌سازی کنونی (نسخهٔ ۲) بیشتر این اصول را نگه داشته ولی با managerهای بیشتر، سامانهٔ افزونه (extension) و یکپارچگی با runtime گسترش یافته است. برای جزئیات معماری کنونی [راهنمای توسعه‌دهنده](docs/developer/DEVELOPER_GUIDE.fa.md) را ببینید.

> راهنماهای کاربر (نصب، پیکربندی، انتشار، داکر، اجرا در ایران) در [docs/fa](docs/fa/README.md) و [docs/en](docs/en/README.md) هستند.

## ۱. نمای کلی

این سند معماری نرم‌افزاری پیشنهادی یک تولیدکنندهٔ سایت استاتیک را شرح می‌دهد. معماری بر پایهٔ اصول شیءگرایی (OOP) طراحی شده تا ماژولار بودن، آزمون‌پذیری، گسترش‌پذیری و نگهداری آسان را تقویت کند. هدف اصلی جدا کردن دغدغه‌هاست تا توسعه‌دهندگان بتوانند مستقل روی بخش‌های مختلف سامانه کار کنند و توسعهٔ بلندمدت و افزودن قابلیت‌ها آسان شود.

## ۲. اصول راهنما

* **ماژولار بودن:** هر جزء باید مستقل و با مسئولیت‌های روشن باشد.
* **گسترش‌پذیری:** افزودن قابلیت، نوع محتوا یا پلاگین تازه نباید به تغییرات بزرگ در هسته نیاز داشته باشد.
* **جداسازی دغدغه‌ها:** نمایش داده، منطق، رندر و عملیات ورودی/خروجی را اجزای جداگانه انجام دهند.
* **آزمون‌پذیری:** هر جزء باید به‌تنهایی به‌آسانی آزموده شود.
* **وضوح:** معماری باید برای توسعه‌دهندگان تازه‌وارد قابل فهم باشد.

## ۳. اجزا و کلاس‌های اصلی

سامانه پیرامون کلاس‌های اصلی زیر ساخته می‌شود:

### ۳.۱. پروژه و پیکربندی

* **`Project`**
    * **مسئولیت:** کل پروژهٔ ساخت سایت را نمایندگی می‌کند. تنظیمات سراسری و مسیرهای منبع و خروجی را مدیریت و روند ساخت را هماهنگ می‌کند.
    * **ویژگی‌ها:**
        * `config: Configuration` - همهٔ تنظیمات پروژه.
        * `site: Site` - شیء اصلی سایتی که ساخته می‌شود.
        * `plugin_manager: PluginManager` - مدیریت پلاگین‌های فعال.
        * `fs_manager: FileSystemManager` - ابزار عملیات فایل.
        * `template_engine_instance: TemplateEngine` - موتور قالب انتخاب‌شده.
    * **متدها:**
        * `__init__(config_path: str)`: پروژه را با بارگذاری پیکربندی آماده می‌کند.
        * `load_plugins()`: پلاگین‌های پیکربندی‌شده را پیدا و بارگذاری می‌کند.
        * `initialize_site()`: شیء `Site` را بر پایهٔ فایل‌های منبع و پیکربندی می‌سازد و پر می‌کند.
        * `build()`: کل روند ساخت سایت را هماهنگ می‌کند (مثلاً hookهای پیش از ساخت، رندر صفحه‌ها، کپی فایل‌های ایستا، hookهای پس از ساخت).
        * `get_template_engine() -> TemplateEngine`: موتور قالب پیکربندی‌شده را برمی‌گرداند.

* **`Configuration`**
    * **مسئولیت:** تنظیمات پروژه را از یک فایل پیکربندی (مثلاً YAML، JSON یا TOML) بارگذاری، نگهداری و در دسترس قرار می‌دهد.
    * **ویژگی‌ها:**
        * `settings: dict` - دیکشنری داخلی همهٔ داده‌های پیکربندی.
        * `source_directory: str` - مسیر منبع محتوا و قالب‌ها.
        * `output_directory: str` - مسیری که سایت ساخته‌شده در آن ذخیره می‌شود.
        * `templates_directory: str` - مسیر فایل‌های قالب درون پوشهٔ منبع.
        * `assets_directory: str` - مسیر فایل‌های ایستا درون پوشهٔ منبع.
        * `pages_directory: str` - مسیر فایل‌های محتوای صفحه‌ها.
        * `default_template: str` - قالب پیش‌فرض وقتی صفحه قالبی مشخص نکرده است.
        * `plugins: list[dict]` - پیکربندی پلاگین‌هایی که بارگذاری می‌شوند.
    * **متدها:**
        * `load(filepath: str)`: پیکربندی را از فایل داده‌شده بارگذاری می‌کند.
        * `get(key: str, default: Any = None) -> Any`: یک تنظیم را برمی‌گرداند.
        * `set(key: str, value: Any)`: یک تنظیم را می‌نویسد (بیشتر برای استفادهٔ داخلی یا پلاگین‌ها).

### ۳.۲. ساختار سایت و محتوا

* **`Site`**
    * **مسئولیت:** سایتی را که ساخته می‌شود نمایندگی می‌کند. همهٔ صفحه‌ها، فایل‌های ایستا و فراداده‌های سراسری سایت را در بر دارد.
    * **ویژگی‌ها:**
        * `name: str` - نام سایت.
        * `base_url: str` - نشانی پایهٔ سایت (برای پیوندهای مطلق).
        * `pages: list[Page]` - مجموعهٔ همهٔ صفحه‌های سایت.
        * `assets: list[Asset]` - مجموعهٔ همهٔ فایل‌های ایستا.
        * `global_data: dict` - داده‌ای که همهٔ صفحه‌ها و قالب‌ها به آن دسترسی دارند (مثلاً ناوبری سایت).
        * `config: Configuration` - ارجاع به پیکربندی پروژه.
    * **متدها:**
        * `add_page(page: Page)`
        * `add_asset(asset: Asset)`
        * `discover_content(source_dir: str, pages_dir_name: str)`: پوشه‌های محتوا را می‌گردد تا شیءهای `Page` بسازد.
        * `discover_assets(source_dir: str, assets_dir_name: str)`: پوشه‌های فایل ایستا را می‌گردد تا شیءهای `Asset` بسازد.
        * `get_page_by_slug(slug: str) -> Page | None`

* **`Page`**
    * **مسئولیت:** یک صفحهٔ سایت را نمایندگی می‌کند.
    * **ویژگی‌ها:**
        * `title: str`
        * `slug: str` - شناسهٔ مناسب نشانی (مثلاً "about-us").
        * `source_filepath: str` - مسیر فایل محتوای اصلی (مثلاً Markdown).
        * `output_filepath: str` - مسیر محاسبه‌شدهٔ فایل HTML خروجی.
        * `template_name: str | None` - نام قالبی که این صفحه با آن رندر می‌شود.
        * `metadata: dict` - front matter یا دیگر داده‌های ویژهٔ صفحه.
        * `raw_content: str` - محتوای خامی که از فایل منبع خوانده شده.
        * `processed_content: str` - محتوا پس از پردازش (مثلاً Markdown به HTML).
        * `sections: list[Section]` - (اختیاری) وقتی ساختار صفحه پیچیده‌تر از یک محتوای اصلی است.
        * `elements: list[Element]` - (جایگزین sections) فهرست تخت عناصر وقتی از بخش‌ها استفاده نمی‌شود.
        * `parent_site: Site` - ارجاع به سایت والد.
    * **متدها:**
        * `__init__(source_filepath: str, config: Configuration, parent_site: Site)`
        * `load_content_and_metadata()`: فایل منبع را می‌خواند و front matter و فراداده را تجزیه می‌کند.
        * `process_content(content_processor: ContentProcessor | None)`: محتوای خام را تبدیل می‌کند (مثلاً Markdown به HTML).
        * `render(template_engine: TemplateEngine, global_data: dict) -> str`: صفحه را به یک رشتهٔ HTML رندر می‌کند.
        * `get_context() -> dict`: بافت (context) داده برای رندر قالب را آماده می‌کند.
        * `calculate_output_path(output_dir: str)`

* **`Section`** (اختیاری، برای چیدمان‌های پیچیدهٔ صفحه)
    * **مسئولیت:** بخشی منطقی و بازاستفاده‌پذیر از صفحه را نمایندگی می‌کند (مثلاً سرصفحه، پاصفحه، نوار کناری، بلوک محتوا).
    * **ویژگی‌ها:**
        * `name: str` - شناسهٔ بخش.
        * `template_name: str | None` - قالب ویژهٔ این بخش.
        * `elements: list[Element]` - عناصر محتوای درون بخش.
        * `data: dict` - داده‌های ویژهٔ این بخش.
    * **متدها:**
        * `add_element(element: Element)`
        * `render(template_engine: TemplateEngine, page_context: dict, global_data: dict) -> str`

* **`Element` (کلاس پایهٔ انتزاعی)**
    * **مسئولیت:** کلاس پایهٔ همهٔ عناصر محتوا (مثلاً پاراگراف، عنوان، تصویر).
    * **ویژگی‌ها:**
        * `element_type: str` - مثلاً 'paragraph' یا 'image'.
        * `attributes: dict` - ویژگی‌های HTML (مثلاً `{'class': 'foo', 'id': 'bar'}`).
    * **متدها:**
        * `render(template_engine: TemplateEngine, context: dict) -> str` (متد انتزاعی که زیرکلاس‌ها پیاده می‌کنند).

* **زیرکلاس‌های مشخص `Element`:**
    * `TextElement(Element)`: `text_content: str`
    * `ImageElement(Element)`: `src: str`، `alt: str`
    * `ListElement(Element)`: `items: list[str | Element]`، `ordered: bool`
    * `CustomHTMLElement(Element)`: `html_string: str`
    * *(در صورت نیاز می‌توان موارد دیگری افزود، مثلاً `VideoElement` یا `TableElement`)*

* **`Asset`**
    * **مسئولیت:** یک فایل ایستا (CSS، JS، تصویر، فونت) را که به پوشهٔ خروجی کپی می‌شود نمایندگی می‌کند.
    * **ویژگی‌ها:**
        * `source_filepath: str`
        * `output_subpath: str` - مسیر نسبی درون پوشهٔ فایل‌های ایستای خروجی.
    * **متدها:**
        * `get_output_path(base_output_dir: str, assets_output_subdir: str) -> str`

### ۳.۳. پردازش و رندر

* **`TemplateEngine` (کلاس پایهٔ انتزاعی / رابط)**
    * **مسئولیت:** رابط رندر قالب را تعریف می‌کند.
    * **متدها:**
        * `render(template_name: str, context: dict) -> str` (انتزاعی)
        * `render_string(template_string: str, context: dict) -> str` (انتزاعی)
        * `load_template(template_name: str)` (انتزاعی، یا درونی)

* **پیاده‌سازی‌های مشخص `TemplateEngine`:**
    * `Jinja2TemplateEngine(TemplateEngine)`: از Jinja2 استفاده می‌کند.
    * `LiquidTemplateEngine(TemplateEngine)`: از Liquid استفاده می‌کند.
    * *(می‌توان موارد دیگری افزود)*

* **`ContentProcessor` (کلاس پایهٔ انتزاعی / رابط)**
    * **مسئولیت:** رابط پردازش محتوای خام صفحه را تعریف می‌کند (مثلاً Markdown به HTML).
    * **متدها:**
        * `process(raw_content: str) -> str` (انتزاعی)

* **پیاده‌سازی‌های مشخص `ContentProcessor`:**
    * `MarkdownProcessor(ContentProcessor)`: Markdown را به HTML تبدیل می‌کند.
    * `PlainTextProcessor(ContentProcessor)`: متن را همان‌طور (یا با قالب‌بندی ساده) عبور می‌دهد.

### ۳.۴. گسترش‌پذیری

* **پلاگین‌ها و افزونه‌ها (از نسخهٔ ۰٫۴ یک سامانه)**
    * از نسخهٔ 0.10 یک کلاس پایه، `wg_contracts.Extension`: متدهایی که نام
      رویدادهای چرخهٔ عمر را دارند hook هستند و متدهای `register_*`
      registryها را پر می‌کنند؛ `BasePlugin` زیرکلاس آن است.
    * پلاگین‌ها (زیرکلاس‌های `BasePlugin` با متدهای hook) و افزونه‌ها
      (بسته‌هایی با `wg-extension.yaml` یا entry point از نوع `wg.extensions`
      که مدل، مقصد frontend، آداپتور runtime، hook ساخت، پلاگین و موتور قالب
      ثبت می‌کنند) در یک فهرست فعال می‌شوند: `extensions.enabled`. فهرست
      `plugins:` در سطح بالا منسوخ است.
    * یک واژگان رویداد: `wg_contracts.hooks.LifecycleEvent`.
    * یک توزیع‌کننده: `core.hooks.HookBus` ابتدا متدهای پلاگین‌ها و سپس
      hookهای ساخت افزونه‌ها را با همان آرگومان‌ها (فیلترشده به آنچه هر hook
      می‌پذیرد) و یک سیاست خطا (سخت‌گیر: `PluginError`؛ آسان‌گیر: ثبت در لاگ) صدا می‌زند.
    * موتورهای قالب آداپتورهایی پشت `engines.factory` هستند
      (`django` پیش‌فرض، `jinja` اختیاری، یا موتوری که افزونه‌ای ثبت کند).
      ابزارهای کمکی قالب یک بار در `engines.helpers` (مستقل از موتور) قرار
      دارند و هر موتور فقط آن‌ها را با نحو خودش ثبت می‌کند. جنگو فقط در
      `engines/django_engine.py` و `engines/wg_template_tags.py` import می‌شود.

* **`PluginManager`**
    * **مسئولیت:** چرخهٔ عمر پلاگین‌ها را مدیریت می‌کند.
    * **ویژگی‌ها:**
        * `plugins: list[Plugin]`
        * `project_ref: Project` - ارجاع به نمونهٔ اصلی پروژه برای بافت.
    * **متدها:**
        * `load_plugins(plugin_configs: list[dict])`: پلاگین‌ها را بر پایهٔ پیکربندی بارگذاری می‌کند.
        * `register_plugin(plugin: Plugin)`
        * `trigger_hook(hook_name: str, *args, **kwargs)`: متد متناظر را روی همهٔ پلاگین‌های ثبت‌شده‌ای که آن hook را پیاده کرده‌اند صدا می‌زند.

* **`Plugin` (کلاس پایهٔ انتزاعی / رابط)**
    * **مسئولیت:** رابط پلاگین‌ها را تعریف می‌کند. پلاگین‌ها می‌توانند به مرحله‌های گوناگون روند ساخت قلاب شوند.
    * **ویژگی‌ها:**
        * `name: str`
    * **متدها (نمونه‌هایی از hookها):**
        * `setup(project: Project)`: هنگام بارگذاری پلاگین صدا زده می‌شود و نمونهٔ پروژه را می‌گیرد.
        * `on_config_loaded(config: Configuration)`
        * `on_before_build(site: Site)`
        * `on_before_page_render(page: Page, context: dict)`
        * `on_after_page_render(page: Page, html_content: str) -> str`: می‌تواند محتوای HTML را تغییر دهد.
        * `on_after_build(site: Site, output_directory: str)`
        * *(در صورت نیاز می‌توان hookهای دیگری تعریف کرد، مثلاً برای انواع تازهٔ عنصر یا توابع تازهٔ قالب)*

### ۳.۵. ابزارها

* **`FileSystemManager`**
    * **مسئولیت:** یک API یکدست برای عملیات فایل‌سیستم فراهم می‌کند که آزمون‌پذیری را آسان می‌کند (می‌توان آن را mock کرد).
    * **متدها:**
        * `read_file(filepath: str) -> str`
        * `write_file(filepath: str, content: str)`
        * `copy_file(source_path: str, dest_path: str)`
        * `copy_directory(source_dir: str, dest_dir: str, exist_ok: bool = False)`
        * `create_directory(dir_path: str, exist_ok: bool = True)`
        * `list_files(directory: str, recursive: bool = False, extensions: list[str] | None = None) -> list[str]`
        * `path_exists(path: str) -> bool`
* **ماژول `logging_setup`**
    * **مسئولیت:** پیکربندی لاگ قابل تنظیم برای کل برنامه که سطح لاگ را بر پایهٔ پیکربندی پروژه تعیین می‌کند.

## ۴. روند کار / جریان داده

1.  **آماده‌سازی:**
    * `Project` با مسیر فایل پیکربندی ساخته می‌شود.
    * `Configuration` تنظیمات را بارگذاری می‌کند.
    * `PluginManager` پلاگین‌های پیکربندی‌شده (`Plugin`) را بارگذاری و آماده می‌کند. پلاگین‌ها hookهای خود را ثبت می‌کنند.
    * نمونهٔ `TemplateEngine` بر پایهٔ پیکربندی ساخته می‌شود.
    * `FileSystemManager` در دسترس است.

2.  **پر کردن سایت (درون `Project.initialize_site()`):**
    * شیء `Site` ساخته می‌شود.
    * `Plugin Hook`: `on_config_loaded`.
    * `Site.discover_content()`: پوشه‌های محتوا را می‌گردد. برای هر فایل محتوا:
        * شیء `Page` ساخته می‌شود.
        * `Page.load_content_and_metadata()` front matter و محتوای خام را تجزیه می‌کند.
        * `Page.process_content()` با یک `ContentProcessor` (مثلاً `MarkdownProcessor`) محتوای خام را تبدیل می‌کند.
        * صفحه به `Site.pages` افزوده می‌شود.
    * `Site.discover_assets()`: پوشه‌های فایل ایستا را می‌گردد، شیءهای `Asset` می‌سازد و به `Site.assets` می‌افزاید.

3.  **روند ساخت (درون `Project.build()`):**
    * `Plugin Hook`: `on_before_build`.
    * **حلقهٔ رندر صفحه‌ها:** برای هر `Page` در `Site.pages`:
        * `Plugin Hook`: `on_before_page_render`.
        * `Page.calculate_output_path()`.
        * `context = Page.get_context()` (دادهٔ صفحه و دادهٔ سراسری سایت را ادغام می‌کند).
        * `html_content = Page.render(template_engine, context)`.
        * `Plugin Hook`: `on_after_page_render` (می‌تواند `html_content` را تغییر دهد).
        * `FileSystemManager.write_file(page.output_filepath, html_content)`.
    * **حلقهٔ کپی فایل‌های ایستا:** برای هر `Asset` در `Site.assets`:
        * `FileSystemManager.copy_file(asset.source_filepath, asset.get_output_path(...))`.
    * `Plugin Hook`: `on_after_build`.

## ۵. ساختار پوشه‌ها (نمونه)

این بخش نمونه‌ای از ساختار پوشه‌های **پروژهٔ کاربر** و **کد منبع خود تولیدکننده** را نشان می‌دهد. ساختار پروژهٔ کاربر از قراردادهای تولیدکننده‌های محبوب سایت استاتیک الهام گرفته و برای هر نوع محتوا یک پوشهٔ سطح بالا دارد.

**ساختار پروژهٔ کاربر (`my-website-project/`)**

my-website-project/
├── _config.yaml                  # Project configuration.
├── _posts/                       # Blog posts (e.g., YYYY-MM-DD-my-post-title.md)
│   └── 2025-06-06-hello-world.md
├── _pages/                       # Other pages like 'About' or 'Contact'.
│   ├── about.md
│   └── contact.md
├── _layouts/                     # Base templates that content is injected into.
│   ├── default.html
│   └── post.html
├── _includes/                    # Reusable template partials (e.g., header, footer).
│   ├── header.html
│   └── footer.html
├── _data/                        # Global data files (e.g., navigation.yml).
│   └── navigation.yml
├── assets/                       # Static files that will be copied over.
│   ├── css/
│   │   └── main.css
│   ├── js/
│   │   └── app.js
│   └── images/
│       └── logo.svg
├── _plugins/                     # Custom local plugins for this specific project.
│   └── my_custom_filter.py
└── _site/                        # Generated website output (ignored by VCS).


**ساختار کد منبع تولیدکننده (`website_generator_program/`)**

website_generator_program/
├── __init__.py
├── main.py                       # CLI entry point.
├── core/
│   ├── init.py
│   ├── project.py
│   ├── site.py
│   ├── config.py
│   └── page.py
├── processors/
│   ├── init.py
│   ├── base_processor.py         # Contains ContentProcessor ABC.
│   └── markdown_processor.py
|   └── factory.py
├── engines/
│   ├── __init__.py
│   ├── base_engine.py            # Contains TemplateEngine ABC.
│   ├── django_engine.py
|   └── factory.py
├── plugins/
│   ├── __init__.py
│   ├── base_plugin.py            # Plugin ABC and PluginManager.
│   └── sitemap_plugin.py         # Example built-in plugin.
└── utils/
    ├── init.py
    |── fs_manager.py
    └── logging_setup.py


## ۶. ملاحظات آینده و نقاط گسترش

* **منابع محتوا:** بارگذاری محتوا را انتزاعی کنید تا پایگاه‌داده، CMS بی‌سر (headless) و API هم پشتیبانی شوند.
* **پوسته‌ها:** یک سامانهٔ رسمی‌تر پوسته (theme) بسازید.
* **چندزبانگی (i18n):** برای پشتیبانی چندزبانه برنامه‌ریزی کنید.
* **ساخت افزایشی:** برای توسعهٔ سریع‌تر فقط محتوای تغییرکرده را دوباره بسازید.
* **حالت سرور:** سرور توسعهٔ داخلی با بارگذاری خودکار.
* **انواع پیشرفتهٔ عنصر:** اجزایی که دادهٔ خودشان را می‌گیرند یا منطق رندر پیچیده دارند.
* **خط لولهٔ داده:** پردازش و تبدیل داده پیش از استفاده در قالب‌ها.

این معماری پایه‌ای استوار برای ساخت یک تولیدکنندهٔ سایت انعطاف‌پذیر و توانمند فراهم می‌کند. هر جزء مسئولیت‌های روشنی دارد که جداسازی دغدغه‌ها را تقویت می‌کند و توسعه، آزمون و گسترش سامانه را در طول زمان آسان‌تر می‌کند.
