# ماژول مدیر پلاگین هسته

[English](core-plugin-manager.md)

## نمای کلی

ماژول `core/plugin_manager.py` کلاس `PluginManager` را تعریف می‌کند که مسئول کشف، بارگذاری و اجرای پلاگین‌ها در روند ساخت است. این ماژول یک سامانهٔ hook پیاده می‌کند که به پلاگین‌ها اجازه می‌دهد در نقاط گوناگون چرخهٔ عمر رفتار تزریق کنند.

پلاگین‌ها کلاس‌های پایتونی در پوشهٔ `plugins/` هستند که از `BasePlugin` ارث می‌برند و در پیکربندی فعال می‌شوند.

## معماری

کشف پلاگین:
1. پوشهٔ `plugins/` را برای فایل‌های پایتون می‌گردد
2. ماژول‌ها را پویا import می‌کند
3. کلاس‌هایی را که از `BasePlugin` ارث می‌برند پیدا می‌کند
4. پلاگین‌های فعال در پیکربندی را نمونه‌سازی می‌کند

اجرای hook متدها را روی همهٔ پلاگین‌های بارگذاری‌شده (اگر وجود داشته باشند) اجرا می‌کند.

## کلاس‌های کلیدی

### PluginManager

کشف، بارگذاری و اجرای hook پلاگین‌ها را مدیریت می‌کند.

#### ویژگی‌ها

- `config: Config` - پیکربندی پروژه
- `site: Site` - نمونهٔ سایت
- `plugins: list[BasePlugin]` - نمونه‌های پلاگین بارگذاری‌شده

#### متدهای کلیدی

- `__init__(config, site)` - مدیر را آماده می‌کند
- `detect_and_load_plugins()` - پلاگین‌ها را از پیکربندی کشف و بارگذاری می‌کند
- `run_hook(hook_name, *args, **kwargs)` - hook را روی همهٔ پلاگین‌ها اجرا می‌کند

## کشف پلاگین‌ها

پوشهٔ `plugins/` را می‌گردد، ماژول‌ها را import می‌کند، زیرکلاس‌های `BasePlugin` را پیدا می‌کند و آن‌هایی را که در `extensions.enabled` آمده‌اند نمونه‌سازی می‌کند.

## سامانهٔ hook

hookها نام متدهایی هستند که در نقاط چرخهٔ ساخت روی پلاگین‌ها صدا زده می‌شوند:
- `after_config_loaded`
- `before_build`
- `after_pages_discovered`
- `after_collections_loaded`
- `after_routes_built`
- `after_build`

## نمونه‌های استفاده

```python
from core.plugin_manager import PluginManager

manager = PluginManager(config, site)
plugins = manager.detect_and_load_plugins()
manager.run_hook('before_build', site=site, config=config)
```

## وابستگی‌ها

- `core.config`: دسترسی به پیکربندی
- `core.site`: نمونهٔ سایت
- `plugins.base_plugin`: کلاس پایهٔ پلاگین
- بیرونی: importlib، inspect، pathlib، logging

## مدیریت خطا

- شکست‌های import را در لاگ ثبت می‌کند
- دربارهٔ پلاگین‌های ناموجود هشدار می‌دهد
- با پلاگین‌های در دسترس به اجرا ادامه می‌دهد

## گسترش‌پذیری

پلاگین‌ها می‌توانند هر متد hookی تعریف کنند تا رفتار ساخت را بدون تغییر کد هسته گسترش دهند.
