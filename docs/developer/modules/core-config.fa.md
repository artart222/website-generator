# ماژول پیکربندی هسته

[English](core-config.md)

## تنظیمات زبان

`site.language` (پیش‌فرض `en`) مقدارهای `site.direction`، `site.locale`،
`site.digits`، `site.calendar` و `site.currency_display` را تعیین می‌کند؛
پیش‌فرض هر کدام `auto` است و با `core.l10n.locale_settings_from_config`
حل می‌شود (`fa` -> `rtl`، `fa-IR`، `persian`، `jalali`، `rial`؛ دیگر
زبان‌های راست‌به‌چپ مانند `ar` و `he` -> `rtl`؛ بقیه -> `ltr`، `latin`،
`gregorian`، `code`؛ `locale` برای `en` برابر `en-US` و در غیر این صورت خود زبان است).
`content.slug_style` (`auto`، `unicode`، `ascii`) رفتار `core.l10n.make_slug` را تعیین می‌کند.

## نمای کلی

ماژول `core/config.py` کلاس `Config` را تعریف می‌کند که مسئول بارگذاری، اعتبارسنجی و دسترسی به تنظیمات پیکربندی پروژه است. این کلاس از یک نگاشت تودرتوی نسخهٔ ۲ (`config.settings`) استفاده می‌کند که با `config.get(...)` نقطه‌دار خوانده می‌شود.

کلاس Config از فایل‌های YAML برای پیکربندی استفاده می‌کند، دسترسی نقطه‌دار به تنظیمات تودرتو می‌دهد و پیش‌فرض‌های کاملی برای همهٔ قابلیت‌ها دارد.

## معماری

پیکربندی از `config.yaml` بارگذاری و با پیش‌فرض‌ها ادغام می‌شود. این کلاس فراهم می‌کند:

- دسترسی نقطه‌دار: `config.get("site.name")`
- ریشهٔ پروژه: `config.project_root` (پوشهٔ فایل پیکربندی)؛ مسیرهای نسبی فایل نسبت به آن هستند
- `config.resolve_path(value)` یک مسیر نسبی به پروژه را حل می‌کند
- بارگذاری پرسروصدا: فایل ناموجود و YAML نادرست `ConfigError` برمی‌انگیزند

## کلاس‌های کلیدی

### Config

کلاس مدیریت پیکربندی.

#### ویژگی‌ها

- `settings: dict[str, Any]` - دیکشنری تودرتوی پیکربندی (تنها منبع حقیقت)
- `config_path: Path | None` - فایل بارگذاری‌شده
- `project_root: Path` - پوشهٔ فایل پیکربندی (پیش از `load`، پوشهٔ کاری)
- `fs_manager: FileSystemPort` - عملیات فایل‌سیستم

#### متدهای کلیدی

- `__init__(fs_manager: FileSystemPort | None = None)` - با پیش‌فرض‌ها آماده می‌کند
- `load(filepath: str | Path)` - پیکربندی YAML را بارگذاری می‌کند؛ وقتی پوشهٔ کاری پوشهٔ پیکربندی نیست، مسیرهای نسبی به پوشهٔ پیکربندی لنگر می‌شوند
- `get(key: str, default: Any = None) -> Any` - دسترسی نقطه‌دار

## ساختار پیکربندی

بخش‌های تودرتوی نسخهٔ ۲:

- `site`: فرادادهٔ سایت و ناوبری؛ `site.base_path` (مثلاً `/repo`) سایت را زیر یک زیرمسیر سرو می‌کند و پیش‌فرض آن مسیر `site.base_url` است
- `content`: مجموعه‌ها، مدل‌ها، پوشه‌های منبع
- `theme`: تنظیمات و جایگزینی‌های پوسته
- `build`: خروجی، قالب‌ها، موتورها، `strict`، `incremental`
- `extensions`: بسته‌های افزونه
- `frontend`: مقصدهای frontend
- `runtime`: یکپارچگی با runtime
- `integrations`: ارائه‌دهندگان پرداخت، اعلان و ارسال
- `plugins`: فهرست منسوخ پلاگین‌ها (از `extensions.enabled` استفاده کنید)
- `experimental`: React، Tailwind، خروجی داده

## اعتبارسنجی

- `version` در ریشه باید `2` باشد
- YAML نادرست یا فایل پیکربندی ناموجود `ConfigError` برمی‌انگیزد
- پیش‌فرض `build.strict` برابر `true` است (برای آسان‌گیری خطاهای پلاگین و runtime از گزینهٔ `--lenient` خط فرمان استفاده کنید)

## نمونه‌های استفاده

```python
from core.config import Config

config = Config()
config.load("config.yaml")
print(config.get("site.name"))
print(config.get("build.output_directory"))
```
