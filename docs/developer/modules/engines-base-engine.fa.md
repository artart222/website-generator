# ماژول موتور پایهٔ قالب

[English](engines-base-engine.md)

## نمای کلی

ماژول `engines/base_engine.py` کلاس پایهٔ انتزاعی `TemplateEngine` را تعریف می‌کند که رابط موتورهای رندر قالب است. این کلاس اجازه می‌دهد موتورهای قالب مختلف (جنگو، Jinja2 و غیره) به جای یکدیگر به کار روند.

کلاس پایه قراردادی را تعریف می‌کند که همهٔ موتورهای قالب باید پیاده کنند.

## معماری

موتورهای قالب متدهای انتزاعی را برای این کارها پیاده می‌کنند:
- رندر قالب با نام
- رندر رشتهٔ قالب
- بارگذاری قالب از فایل‌سیستم

## کلاس‌های کلیدی

### TemplateEngine

کلاس پایهٔ انتزاعی موتورهای قالب.

#### متدهای انتزاعی

- `render(template_name: str, context: dict) -> str` - قالب نام‌دار را با بافت رندر می‌کند
- `render_from_string(template_string: str, context: dict) -> str` - قالب رشته‌ای را رندر می‌کند
- `load_template(template_name: str) -> Template | str` - قالب را با نام بارگذاری می‌کند

## پیاده‌سازی

پیاده‌سازی‌های مشخص:
- `DjangoEngine` در `django_engine.py`
- تابع factory در `factory.py` موتورها را با نام می‌سازد

## نمونه‌های استفاده

```python
from engines.base_engine import TemplateEngine

class MyEngine(TemplateEngine):
    def render(self, template_name, context):
        # implementation
        pass
```

## وابستگی‌ها

- بیرونی: abc (برای ABC)

## مدیریت خطا

متدهای انتزاعی اگر بازنویسی نشوند NotImplementedError برمی‌انگیزند.

## گسترش‌پذیری

موتورهای قالب تازه را می‌توان با پیاده کردن رابط TemplateEngine افزود.
