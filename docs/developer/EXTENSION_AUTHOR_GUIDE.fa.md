# راهنمای نویسندگان افزونه

[English](EXTENSION_AUTHOR_GUIDE.md)

این راهنما توضیح می‌دهد چطور برای تولیدکنندهٔ سایت یک افزونه (extension) بسازید و ثبت کنید.

## ساختار بستهٔ افزونه

بستهٔ افزونهٔ محلی باید زیر `extensions/<name>/` باشد و می‌تواند این‌ها را داشته باشد:

- `wg-extension.yaml` — مانیفست افزونه
- `extension.py` — ماژول نقطهٔ ورود پایتون
- `templates/` — قالب‌هایی که افزونه فراهم می‌کند
- `assets/` — فایل‌های ایستایی که در خروجی ساخت کپی می‌شوند
- `islands/*.js` — کد مرورگر که در اسکریپت islands (`wg-islands.js`) گنجانده می‌شود

## قالب مانیفست

یک `wg-extension.yaml` حداقلی:

```yaml
name: my-extension
version: 1
python:
  entrypoint: extensions.my_extension.extension:get_extension
```

اگر `python.entrypoint` نیامده باشد، تولیدکننده یک نقطهٔ ورود پیش‌فرض را از نام نرمال‌شدهٔ بسته پیدا می‌کند.

## نقطهٔ ورود پایتون

نقطهٔ ورود می‌تواند یکی از این‌ها را در اختیار بگذارد:

- یک تابع که نمونهٔ افزونه را برمی‌گرداند
- یک کلاس که سازنده‌اش نمونهٔ افزونه را برمی‌گرداند

از نسخهٔ 0.10 یک کلاس پایه وجود دارد: `wg_contracts.Extension` (با نام
`BaseExtension` هم در دسترس است و `BasePlugin` زیرکلاس آن است). یک افزونه
هر ترکیبی از این دو کار را انجام می‌دهد:

- **قلاب‌ها**: متدی که نامش نام یک رویداد چرخهٔ عمر است (`before_build`،
  `after_page_rendered`، `modify_template_context`، `inject_css` و ...؛
  `wg_contracts.hooks.LifecycleEvent` را ببینید) روی همان رویداد اجرا می‌شود.
  فقط آرگومان‌های کلیدی‌ای را می‌گیرد که نام می‌برد، یا با `**kwargs` همه را.
- **registryها**: متدهای ثبت اختیاری زیر.

همین کلاس را می‌توان به‌صورت بسته (entry point یا `wg-extension.yaml`) یا
مستقیم به شکل `"module:Class"` در `extensions.enabled` فعال کرد.

```python
from wg_contracts import Extension


class Banner(Extension):
    def inject_css(self, page):
        return "/assets/banner.css"

    def after_build(self, site, **kwargs):
        print(f"{len(site.pages)} pages built")
```

متدهای ثبت این‌ها هستند:

- `register_models(registry)`
- `register_frontend_targets(registry)`
- `register_runtime_adapters(registry)`
- `register_build_hooks(registry)`
- `register_cli_commands(registry)`
- `register_plugins(registry)`
- `register_template_engines(registry)`
- `register_content_sources(registry)`

نمونه:

```python
from wg_contracts import BaseExtension

class MyExtension(BaseExtension):
    def register_build_hooks(self, registry):
        registry.register("after_build", self.on_after_build)

    def on_after_build(self, **kwargs):
        print("Extension after_build hook")


def get_extension():
    return MyExtension()
```

## متدهای کمکی ثبت

برای گسترش رفتار هسته از registryهای فراهم‌شده استفاده کنید.

- `registry.register(name, value, metadata=...)` برای تعریف‌های نام‌دار
- `registry.register_many(...)` وقتی چند تعریف مدل یا آداپتور فراهم می‌کنید
- `BuildHookRegistry.register(hook_name, func)` برای اجرای hookهای چرخهٔ عمر

## منبع‌های محتوا

منبع محتوا یک مجموعه را از جایی جز پوشهٔ سایت پر می‌کند (یک CMS بی‌سر،
پایگاه داده، مخزن دیگر). یک factory را با یک نام ثبت کنید؛ مجموعه با
`source: {type: <name>, ...}` از آن استفاده می‌کند:

```python
class NotesSource:
    def documents(self, settings):
        return [{"id": "1", "body": "# Hi", "metadata": {"title": "Hi"}}]


class MyExtension(BaseExtension):
    def register_content_sources(self, registry):
        registry.register("notes", NotesSource)
```

`documents(settings)` نگاشت `source` مجموعه را می‌گیرد و برای هر سند یک
dict برمی‌گرداند: `id` (اجباری و یکتا)، `body`، `format` (`markdown` یا
`html`) و `metadata` (front matter). پروتکل آن
`wg_contracts.ports.ContentSourcePort` است؛ برای خطای خوانا در ساخت،
`core.content_sources.ContentSourceError` را raise کنید.

## کشف قالب‌ها و فایل‌های ایستا

وقتی افزونه بارگذاری شود، تولیدکننده پوشه‌های `templates/` و `assets/` آن را در بر می‌گیرد.

- فایل‌های `templates/` به مسیر جست‌وجوی قالب فعال افزوده می‌شوند
- `assets/` در `output/assets/extensions/<slugified-extension-name>/` کپی می‌شوند
- `templates/layouts/<name>.html` یک چیدمان بازگشتی است: صفحه‌ای با
  `layout: <name>` اگر پوستهٔ فعال `layouts/<name>.html` داشته باشد از آن،
  وگرنه از چیدمان افزونه (چیدمان محصول `wg-commerce` این‌طور کار می‌کند)
  و در غیر این صورت از چیدمان `document` پوسته استفاده می‌کند
- فایل‌های `islands/*.js` به ترتیب نام به اسکریپت `static_islands_bundle`
  افزوده می‌شوند. هر کدام به شکل `(function (wg) { ... })(window.wgIslands)`
  اجرا می‌شود؛ `wg` این‌ها را دارد: `t(key, fallback)` (پیام‌های
  `islands.*`)، `formatNumber`، `formatMoney`، `resolveUrl`،
  `getRuntimeConfig`، `findRuntimeTarget`، `basePath`، `settings`،
  `register(component, mount)` برای عناصری با
  `data-wg-island data-wg-component="<component>"` و `onReady(fn)`

## قالب‌های آغازین

یک بسته می‌تواند با گروه entry point به نام `wg.starters` قالب‌هایی برای
`wg init --starter <name>` بیفزاید. entry point تابعی است که
`{Path: text}` برمی‌گرداند (برای پیکربندی و تنظیمات پوسته از
`core.starters.common_files(config_yaml)` استفاده کنید):

```toml
[project.entry-points."wg.starters"]
store = "wg_commerce.starters:store_files"
```

## پیکربندی مسیر محلی

افزونه‌های محلی می‌توانند با تنظیم `extensions.local_paths` در `config.yaml` بیرون از `extensions/` باشند.

نمونه:

```yaml
extensions:
  local_paths:
    - ./extensions
    - ./custom_extensions
  enabled:
    - my-extension
```

## آزمودن افزونه‌ها

- افزونه را در `config.yaml` فعال کنید
- `wg build` را اجرا کنید
- مطمئن شوید خروجی ساخته‌شده جایگزینی‌های قالب، فایل‌های ایستا یا محتوای ساخته‌شده با hook را دارد
