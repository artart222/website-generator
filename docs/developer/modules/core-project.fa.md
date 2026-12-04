# ماژول پروژهٔ هسته

[English](core-project.md)

## نمای کلی

ماژول `core/project.py` کلاس `Project` را تعریف می‌کند که هماهنگ‌کنندهٔ مرکزی روند ساخت سایت است. این کلاس همهٔ managerهای زیرسامانه‌ها (پوسته، پلاگین، افزونه، frontend، runtime) را آماده و هماهنگ می‌کند، چرخهٔ ساخت را با hookها مدیریت می‌کند و ساخت سایت را از پیکربندی تا خروجی سرتاسر انجام می‌دهد.

کلاس Project برای موتورهای قالب و پردازشگرها از الگوی factory پیروی می‌کند، برای گسترش‌پذیری از سامانهٔ hook استفاده می‌کند و ترتیب درست مرحله‌های ساخت را تضمین می‌کند.

## معماری

Project ریشهٔ ترکیب است و این‌ها را کنار هم می‌گذارد:
- مدیریت پیکربندی
- کشف و مدل‌سازی محتوای سایت
- رندر قالب
- پردازش فایل‌های ایستا
- اجرای پلاگین‌ها و افزونه‌ها
- ساخت مقصدهای frontend
- یکپارچگی با runtime

## کلاس‌های کلیدی

### Project

کلاس اصلی هماهنگ‌کنندهٔ ساخت.

#### ویژگی‌ها

- `config: Config` - شیء پیکربندی پروژه
- `site: Site` - مدل سایت در حافظه
- `router: Router` - منطق مسیریابی نشانی‌ها
- `theme_manager: ThemeManager` - بارگذاری و جایگزینی پوسته
- `plugin_manager: PluginManager` - کشف و اجرای پلاگین‌ها
- `extension_manager: ExtensionManager` - مدیریت بسته‌های افزونه
- `frontend_manager: FrontendManager` - ساخت مقصدهای frontend
- `runtime_manager: RuntimeManager` - یکپارچگی با runtime
- `template_engine: TemplateEngine` - نمونهٔ موتور قالب پیکربندی‌شده
- `fs_manager: FileSystemManager` - ابزار عملیات فایل‌سیستم

#### متدهای کلیدی

- `__init__(config: Config)` - همهٔ managerها را آماده و موتور قالب را راه‌اندازی می‌کند
- `build()` - کل خط لولهٔ ساخت را با اجرای hookها اجرا می‌کند
- `_discover_and_load_pages()` - پوشه‌های منبع را برای فایل‌های محتوا می‌گردد
- `_apply_content_models()` - ساختار محتوا را اعتبارسنجی و اعمال می‌کند
- `_assign_routes()` - مسیرهای خروجی و نشانی‌ها را می‌سازد
- `_render_pages()` - همهٔ صفحه‌ها را به HTML رندر می‌کند
- `_export_json_data()` - دادهٔ صفحه‌ها را به JSON خروجی می‌گیرد
- `_copy_assets()` - فایل‌های ایستا را به خروجی کپی می‌کند
- `_build_tailwind()` - در صورت پیکربندی، Tailwind CSS را می‌سازد

## چرخهٔ ساخت

متد `build()` این مرحله‌ها را هماهنگ می‌کند:

1. hookهای پیش از ساخت (افزونه‌ها و پلاگین‌ها)
2. آماده‌سازی پوشهٔ خروجی
3. گرفتن snapshot کاتالوگ runtime
4. کشف صفحه‌ها و پردازش محتوا
5. اعمال مدل‌های محتوا
6. بارگذاری دادهٔ سایت
7. تخصیص مسیرها
8. رندر صفحه‌ها
9. خروجی JSON
10. ساخت مقصدهای frontend
11. نوشتن مانیفست runtime
12. ساخت Tailwind CSS
13. کپی فایل‌های ایستا
14. hookهای پس از ساخت

## نمونه‌های استفاده

```python
from core.config import Config
from core.project import Project

# Load configuration
config = Config()
config.load('config.yaml')

# Create and build project
project = Project(config)
project.build()
```

## وابستگی‌ها

- `engines.factory`: ساخت موتور قالب
- `processor.factory`: ساخت پردازشگر محتوا
- `utils.fs_manager`: عملیات فایل
- ماژول‌های هسته: config، site، router، theme_manager و غیره
- بیرونی: yaml، slugify، pathlib

## مدیریت خطا

- اعتبارسنجی می‌کند که پوشهٔ خروجی ریشهٔ پروژه نباشد
- شکست snapshot کاتالوگ runtime را بی‌دردسر مدیریت می‌کند
- پیشرفت و خطاهای ساخت را در لاگ ثبت می‌کند

## گسترش‌پذیری

از این راه‌ها گسترش را پشتیبانی می‌کند:
- hookهای پلاگین در نقاط چرخهٔ عمر
- hookهای ساخت افزونه‌ها
- موتورهای قالب سفارشی از راه factory
- پردازشگرهای محتوا از راه factory
