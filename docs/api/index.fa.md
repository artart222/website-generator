# مرجع API

[English](index.md)

این بخش مستندات مرجع کامل همهٔ کلاس‌ها، متدها و تابع‌های عمومی کد Website Generator را فراهم می‌کند.

## ماژول‌های هسته

### مدیریت پروژه
- [Project](classes.fa.md#Project) - هماهنگ‌کنندهٔ اصلی ساخت
- [Config](classes.fa.md#Config) - مدیریت پیکربندی
- [Site](classes.fa.md#Site) - مدل سایت در حافظه
- [Page](classes.fa.md#Page) - نمایندهٔ یک صفحه

### managerها
- [PluginManager](classes.fa.md#PluginManager) - کشف و اجرای پلاگین‌ها
- [ExtensionManager](classes.fa.md#ExtensionManager) - مدیریت بسته‌های افزونه
- [ThemeManager](classes.fa.md#ThemeManager) - بارگذاری و جایگزینی پوسته
- [FrontendManager](classes.fa.md#FrontendManager) - ساخت مقصدهای frontend
- [RuntimeManager](classes.fa.md#RuntimeManager) - یکپارچگی با runtime

### موتورها
- [TemplateEngine](classes.fa.md#TemplateEngine) - رابط انتزاعی موتور قالب
- [DjangoEngine](classes.fa.md#DjangoEngine) - پیاده‌سازی قالب جنگو

### پردازشگرها
- [ContentProcessor](classes.fa.md#ContentProcessor) - پردازش انتزاعی محتوا
- [MarkdownProcessor](classes.fa.md#MarkdownProcessor) - تبدیل Markdown به HTML

### پلاگین‌ها
- [BasePlugin](classes.fa.md#BasePlugin) - کلاس پایهٔ پلاگین

### افزونه‌ها
- [BaseExtension](classes.fa.md#BaseExtension) - کلاس پایهٔ افزونه

### ابزارها
- [FileSystemManager](classes.fa.md#FileSystemManager) - ابزار عملیات فایل

## استفاده

همهٔ کلاس‌ها از ماژول‌های خودشان import می‌شوند:

```python
from core.project import Project
from core.config import Config
# etc.
```

برای امضای متدها و نمونه‌های استفاده، مستندات هر کلاس را ببینید.
