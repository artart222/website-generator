# مرجع کلاس‌های API

[English](classes.md)

## Project

کلاس اصلی هماهنگ‌کنندهٔ ساخت.

### سازنده
```python
Project(config: Config)
```

### متدها

#### build() -> None
کل خط لولهٔ ساخت را اجرا می‌کند.

**مرحله‌های چرخهٔ عمر:**
1. hookهای پیش از ساخت
2. آماده‌سازی پوشهٔ خروجی
3. snapshot کاتالوگ runtime
4. کشف و پردازش صفحه‌ها
5. اعمال مدل‌های محتوا
6. بارگذاری دادهٔ سایت
7. تخصیص مسیرها
8. رندر صفحه‌ها
9. خروجی JSON
10. ساخت مقصدهای frontend
11. نوشتن مانیفست runtime
12. ساخت Tailwind
13. کپی فایل‌های ایستا
14. hookهای پس از ساخت

#### _discover_and_load_pages() -> None
پوشه‌های منبع را برای فایل‌های محتوا می‌گردد و نمونه‌های Page می‌سازد.

#### _apply_content_models(only_missing: bool = False) -> None
ساختار محتوا را اعتبارسنجی و روی صفحه‌ها اعمال می‌کند.

#### _assign_routes() -> None
مسیرهای خروجی و نشانی‌های همهٔ صفحه‌ها را می‌سازد.

#### _render_pages() -> None
همهٔ صفحه‌ها را با قالب‌ها به HTML رندر می‌کند.

#### _export_json_data() -> None
دادهٔ صفحه‌ها را به‌صورت فایل‌های JSON خروجی می‌گیرد.

#### _copy_assets() -> None
فایل‌های ایستا را به پوشهٔ خروجی کپی می‌کند.

### ویژگی‌ها
- `config: Config` - پیکربندی پروژه
- `site: Site` - مدل سایت
- `template_engine: TemplateEngine` - موتور قالب فعال

---

## Config

کلاس مدیریت پیکربندی.

### سازنده
```python
Config(fs_manager: FileSystemManager = None)
```

### متدها

#### load(filepath: str) -> None
پیکربندی YAML را از فایل بارگذاری می‌کند.

#### get(key: str, default: Any = None) -> Any
مقدار پیکربندی را با نشانه‌گذاری نقطه‌دار برمی‌گرداند.

**نمونه‌ها:**
```python
config.get('site.name')
config.get('build.output_directory', './output')
```

#### validate() -> None
پیکربندی را اعتبارسنجی و هشدارها را گردآوری می‌کند.

**برمی‌انگیزد:**
- `ValueError` برای نسخه‌های نادرست یا موتورهای پشتیبانی‌نشده

### ویژگی‌ها
- `settings: dict[str, Any]` - دیکشنری پیکربندی
- `warnings: list[str]` - هشدارهای اعتبارسنجی

---

## Site

مدل سایت در حافظه.

### سازنده
```python
Site(config: Config)
```

### متدها

#### add_page(page: Page) -> None
صفحه‌ای به سایت می‌افزاید.

#### get_pages() -> list[Page]
همهٔ صفحه‌ها را برمی‌گرداند.

#### get_page_by_url(url: str) -> Page | None
صفحه را با نشانی مطلق پیدا می‌کند.

#### build_navigation() -> list[dict[str, Any]]
ناوبری را از پیکربندی می‌سازد.

### ویژگی‌ها
- `pages: list[Page]` - همهٔ صفحه‌ها
- `data: dict[str, Any]` - دادهٔ سراسری سایت
- `navigation_items: list[dict[str, Any]]` - ساختار ناوبری

---

## Page

نمایندهٔ یک صفحه.

### سازنده
```python
Page(source_filepath: str, config: Config, fs_manager: FileSystemManager = None)
```

### متدها

#### load(content_processor: ContentProcessor = None) -> None
محتوای صفحه را بارگذاری و پردازش می‌کند.

#### process_content(content_processor: ContentProcessor) -> None
محتوای خام را به قالب پردازش‌شده تبدیل می‌کند.

#### process_metadata(content_processor: ContentProcessor) -> None
فراداده را از front matter استخراج می‌کند.

### ویژگی‌ها
- `title: str` - عنوان صفحه
- `slug: str` - slug نشانی
- `processed_content: str` - محتوای رندرشده
- `metadata: dict[str, Any]` - دادهٔ front matter
- `abs_url: str` - نشانی مطلق
- `output_path: Path` - مسیر فایل خروجی

---

## PluginManager

کشف و اجرای پلاگین‌ها.

### سازنده
```python
PluginManager(config: Config, site: Site)
```

### متدها

#### detect_and_load_plugins() -> list[BasePlugin]
پلاگین‌ها را از پیکربندی کشف و بارگذاری می‌کند.

#### run_hook(hook_name: str, **kwargs) -> None
متد hook را روی همهٔ پلاگین‌ها اجرا می‌کند.

### ویژگی‌ها
- `plugins: list[BasePlugin]` - پلاگین‌های بارگذاری‌شده

---

## ExtensionManager

مدیریت بسته‌های افزونه.

### سازنده
```python
ExtensionManager(config: Config, fs_manager: FileSystemManager)
```

### متدها

#### detect_and_load_extensions() -> None
بسته‌های افزونه را بارگذاری می‌کند.

#### run_build_hook(hook_name: str, **kwargs) -> list[Any]
hookهای ساخت افزونه‌ها را اجرا می‌کند.

### ویژگی‌ها
- `extensions: list[LoadedExtension]` - افزونه‌های بارگذاری‌شده
- `api: ExtensionAPI` - registryهای افزونه

---

## TemplateEngine

رابط انتزاعی موتور قالب.

### متدهای انتزاعی

#### render(template_name: str, context: dict) -> str
قالب نام‌دار را رندر می‌کند.

#### render_from_string(template_string: str, context: dict) -> str
رشتهٔ قالب را رندر می‌کند.

#### load_template(template_name: str) -> Template | str
قالب را با نام بارگذاری می‌کند.

---

## BasePlugin

کلاس پایهٔ پلاگین.

### متدها

#### __init__() -> None
پلاگین را آماده می‌کند.

### دکوراتورها

#### @log_hook
اجرای hook را خودکار در لاگ ثبت می‌کند.

---

## ContentProcessor

رابط انتزاعی پردازش محتوا.

### متدهای انتزاعی

#### process(content: str) -> str
محتوا را پردازش می‌کند.

#### get_metadata() -> dict[str, Any]
فراداده را استخراج می‌کند.

---

## FileSystemManager

ابزار عملیات فایل.

### متدها

#### read_file(path: Path) -> str
محتوای فایل را می‌خواند.

#### write_file(path: Path, content: str) -> None
محتوا را در فایل می‌نویسد.

#### create_directory(path: Path) -> None
پوشه می‌سازد.

#### copy_file(src: Path, dst: Path) -> None
فایل را کپی می‌کند.
