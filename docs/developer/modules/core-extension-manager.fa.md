# ماژول مدیر افزونهٔ هسته

[English](core-extension-manager.md)

## نمای کلی

ماژول `core/extension_manager.py` کلاس `ExtensionManager` را تعریف می‌کند که بارگذاری و مدیریت بسته‌های افزونه را انجام می‌دهد. افزونه‌ها بسته‌هایی قابل نصب‌اند که مدل محتوا، مقصد frontend، آداپتور runtime، hook ساخت و فرمان خط فرمان فراهم می‌کنند.

سامانهٔ افزونه به بسته‌های دیگران اجازه می‌دهد بدون تغییر کد هسته، کارکرد تولیدکننده را گسترش دهند.

## معماری

بارگذاری افزونه:
1. افزونه‌ها را از پیکربندی و بسته‌های نصب‌شده کشف می‌کند
2. مانیفست افزونه‌ها را بارگذاری می‌کند
3. کلاس‌های افزونه را نمونه‌سازی می‌کند
4. hookهای ثبت را برای پر کردن registryها صدا می‌زند

برای مدل‌ها، hookها، مقصدها و غیره registry فراهم می‌کند.

## کلاس‌های کلیدی

### ExtensionManager

بارگذاری بسته‌های افزونه و registryها را مدیریت می‌کند.

#### ویژگی‌ها

- `config: Config` - پیکربندی پروژه
- `fs_manager: FileSystemManager` - عملیات فایل
- `extensions: list[LoadedExtension]` - افزونه‌های بارگذاری‌شده
- `api: ExtensionAPI` - registryهای افزونه

#### متدهای کلیدی

- `__init__(config, fs_manager)` - مدیر را آماده می‌کند
- `detect_and_load_extensions()` - افزونه‌ها را از پیکربندی بارگذاری می‌کند
- `run_build_hook(hook_name, **kwargs)` - hookهای ساخت را اجرا می‌کند

### ExtensionAPI

registryهای تغییرپذیر برای افزونه‌ها.

#### ویژگی‌ها

- `models: ContentModelRegistry` - تعریف‌های مدل محتوا
- `frontend_targets: DefinitionRegistry` - مقصدهای ساخت frontend
- `runtime_adapters: DefinitionRegistry` - آداپتورهای یکپارچگی با runtime
- `build_hooks: BuildHookRegistry` - hookهای چرخهٔ ساخت
- `commands: CommandRegistry` - فرمان‌های خط فرمان

### LoadedExtension

فرادادهٔ افزونهٔ بارگذاری‌شده.

#### ویژگی‌ها

- `name: str` - نام افزونه
- `manifest: dict[str, Any]` - مانیفست افزونه
- `root_dir: Path | None` - پوشهٔ افزونه
- `instance: Any` - نمونهٔ افزونه

## کشف افزونه‌ها

افزونه‌ها را از این‌جاها بارگذاری می‌کند:
- فهرست پیکربندی `extensions.enabled` (بسته‌های نصب‌شده)
- پوشه‌های `extensions.local_paths` (افزونه‌های محلی)

## hookهای ثبت

افزونه‌ها این متدها را پیاده می‌کنند:
- `register_models(api)` - افزودن مدل محتوا
- `register_frontend_targets(api)` - افزودن مقصد frontend
- `register_runtime_adapters(api)` - افزودن آداپتور runtime
- `register_build_hooks(api)` - افزودن hook ساخت
- `register_cli_commands(api)` - افزودن فرمان خط فرمان

## نمونه‌های استفاده

```python
from core.extension_manager import ExtensionManager

manager = ExtensionManager(config, fs_manager)
manager.detect_and_load_extensions()
models = manager.api.models
```

## وابستگی‌ها

- `core.config`: پیکربندی
- `core.content_models`: registry مدل‌ها
- `utils.fs_manager`: عملیات فایل
- بیرونی: importlib، inspect، yaml، pathlib، logging

## مدیریت خطا

- برای شکست بارگذاری `ExtensionLoadError` برمی‌انگیزد
- مشکلات بارگذاری را در لاگ ثبت می‌کند
- با افزونه‌های در دسترس ادامه می‌دهد

## گسترش‌پذیری

افزونه‌ها می‌توانند مدل، hook و یکپارچگی سفارشی ثبت کنند تا تولیدکننده را گسترش دهند.
