# ماژول صفحهٔ هسته

[English](core-page.md)

## نمای کلی

ماژول `core/page.py` کلاس `Page` را تعریف می‌کند که هر سند محتوایی سایت را نمایندگی می‌کند. این کلاس فایل‌های منبع را بارگذاری، محتوا و فراداده را پردازش و ویژگی‌های صفحه را برای رندر و مسیریابی نگه می‌دارد.

کلاس Page همهٔ داده‌های یک صفحه را، از فایل منبع تا خروجی رندرشده، در بر دارد: فرادادهٔ front matter، محتوای پردازش‌شده و اطلاعات مسیریابی.

## معماری

نمونه‌های Page هنگام کشف محتوا ساخته و با این‌ها پر می‌شوند:
- `read_source_file()` - محتوای خام را بارگذاری می‌کند
- `process_content()` - Markdown را به HTML تبدیل می‌کند
- `process_metadata()` - front matter به زبان YAML را استخراج می‌کند
- `_populate_attributes()` - فراداده را به ویژگی‌ها نگاشت می‌کند

## کلاس‌های کلیدی

### Page

یک سند منبع یا صفحهٔ ساخته‌شده را نمایندگی می‌کند.

#### ویژگی‌ها

- `source_filepath: Path` - مسیر فایل منبع
- `raw_content: str` - محتوای خام فایل
- `processed_content: str` - محتوای HTML پردازش‌شده
- `metadata: dict[str, Any]` - دادهٔ front matter
- `title: str` - عنوان صفحه
- `slug: str` - slug نشانی
- `page_type: str | None` - نوع محتوا
- `summary/description: str` - توضیح‌های صفحه
- `author/keywords/tags/categories: list[str]` - فهرست‌های فراداده
- `date: str` - تاریخ انتشار
- `draft: bool` - وضعیت پیش‌نویس
- `image: str` - تصویر شاخص
- `collection: str | None` - نام مجموعه
- `layout: str | None` - چیدمان قالب
- `blocks/islands: list[dict[str, Any]]` - بلوک‌های صفحه
- `output_path: Path | None` - مسیر فایل ساخته‌شده
- `abs_url/root_rel_url: str` - نشانی‌ها

#### متدهای کلیدی

- `__init__(source_filepath, config, fs_manager)` - صفحه را آماده می‌کند
- `load(content_processor)` - محتوا را بارگذاری و پردازش می‌کند
- `read_source_file()` - فایل منبع را می‌خواند
- `process_content(content_processor)` - محتوا را پردازش می‌کند
- `process_metadata(content_processor)` - فراداده را استخراج می‌کند
- `_populate_attributes()` - فراداده را به ویژگی‌ها نگاشت می‌کند

## پردازش محتوا

از پردازشگرهای محتوا برای انواع فایل (Markdown و غیره) پشتیبانی می‌کند که front matter را استخراج و محتوا را تبدیل می‌کنند.

## نمونه‌های استفاده

```python
from core.page import Page
from core.config import Config

config = Config()
page = Page('source/index.md', config, fs_manager)
page.load(content_processor)
print(page.title)
```

## وابستگی‌ها

- `processor.base_processor`: رابط پردازش محتوا
- `utils.fs_manager`: عملیات فایل
- `core.config`: پیکربندی
- بیرونی: pathlib، slugify، logging

## مدیریت خطا

- فایل‌های منبع ناموجود را بی‌دردسر مدیریت می‌کند
- ساختار فراداده را اعتبارسنجی می‌کند
- عملیات بارگذاری را در لاگ ثبت می‌کند

## گسترش‌پذیری

پلاگین‌ها و مدل‌های محتوا می‌توانند ویژگی‌های صفحه را با فیلدهای سفارشی گسترش دهند.
