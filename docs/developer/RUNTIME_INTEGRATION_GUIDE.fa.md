# راهنمای یکپارچگی با runtime

[English](RUNTIME_INTEGRATION_GUIDE.md)

این راهنما الگوهای پشتیبانی‌شدهٔ یکپارچگی تولیدکنندهٔ سایت با runtime را شرح می‌دهد.

## مقصد runtime پشتیبانی‌شده

تولیدکننده مقصدهای runtime از نوع `django_service` را پشتیبانی می‌کند.

نمونهٔ مقصد:

```yaml
runtime:
  targets:
    - name: commerce-api
      type: django_service
      public_base_url: http://localhost:8787
```

## روند کار snapshot کاتالوگ

برای گرفتن داده‌های runtime در زمان ساخت از snapshot کاتالوگ runtime استفاده کنید.

```yaml
runtime:
  catalog_snapshot:
    enabled: true
    target: commerce-api
    url_path: /catalog/snapshot
    output_dir: ./output/data/runtime
```

وقتی فعال باشد، ساخت از مقصد runtime درخواست می‌کند و دادهٔ دریافتی را در `output_dir` پیکربندی‌شده می‌نویسد.

## مجموعه‌های متکی به runtime

مجموعه‌های متکی به runtime را می‌توان برای رندر کاتالوگ محصولات یا دیگر محتوای مبتنی بر API پیکربندی کرد.

نمونه:

```yaml
content:
  collections:
    shop:
      type: runtime_catalog
      model: product
      route:
        prefix: shop
      layout: product
```

مقصد runtime باید ساختار و مدل مورد انتظار را ارائه کند تا ساخت بتواند صفحه‌ها را درست بسازد.

## همراه runtime جنگو

برنامهٔ runtime جنگوی همراه در `wg_runtime/` است.

برای اجرای آن روی سیستم خودتان:

```bash
python wg_runtime/manage.py migrate
python wg_runtime/manage.py createsuperuser
python wg_runtime/manage.py bootstrap_runtime_roles
python wg_runtime/manage.py runserver 127.0.0.1:8787
```

رابط پنل مدیریت runtime در `http://127.0.0.1:8787/admin/` در دسترس است.

### زبان‌ها

runtime برای gettext جنگو آماده شده است: `LANGUAGES` فارسی و انگلیسی است،
`LocaleMiddleware` زبان را از `Accept-Language` انتخاب می‌کند و
`RUNTIME_LANGUAGE_CODE` (پیش‌فرض `en-us`) زبان پیش‌فرض را تعیین می‌کند.
برچسب‌های وضعیت سفارش، پرداخت و رویداد با `gettext_lazy` علامت خورده و در
`wg_runtime/locale/fa/LC_MESSAGES/django.po` ترجمه شده‌اند. پس از ویرایش یک
فایل `.po` دستور `python scripts/compile_messages.py` را اجرا کنید (به GNU
gettext نیازی نیست)؛ گزینهٔ `--check` (مثل CI) وقتی یک `.mo` کامپایل‌شده
کهنه باشد شکست می‌خورد. مقدار فیلدهای API مانند `status: "paid"` کدهای
ترجمه‌نشده می‌مانند؛ ویترین آن‌ها را با رشته‌های `islands.status_*` ترجمه می‌کند.

## پنل مدیریت runtime و بررسی سفارش‌ها

همراه runtime یک رابط مدیریت جنگو برای بررسی وضعیت سفارش، پرداخت و کاتالوگ دارد.

- سفارش‌ها برای ممیزی فقط‌خواندنی‌اند
- تنظیم موجودی و ویرایش محصول عملیاتی می‌مانند
- رویدادهای runtime را می‌توان با ابزارهای پنل دوباره اجرا یا دوباره در صف گذاشت
- ورود برای هر حساب و هر نشانی IP محدود است (`WG_ADMIN_LOGIN_*`)؛
  `manage.py admin_unlock --user NAME` قفل را باز می‌کند (بخش
  [محدودیت ورود به پنل مدیریت](../fa/commerce.md#محدودیت-ورود-به-پنل-مدیریت) را ببینید)

## افزودن درگاه پرداخت

یک درگاه یک کلاس است که `wg_contracts.integrations.PaymentProviderAdapter`
را پیاده می‌کند؛ هسته و runtime تغییر نمی‌کنند. آن را از بستهٔ خودتان ثبت
کنید و بسته را در `WG_RUNTIME_ADAPTER_PROVIDERS` بیاورید:

```python
class MyGateway:
    name = "mypsp.gateway"
    verifies_with_provider = True  # verify_callback asks the PSP itself

    def create_checkout_session(self, payload, provider_config): ...
    def verify_callback(self, payload, provider_config): ...
    def get_public_order_status(self, order_id, provider_config): ...
    def supports_currency(self, code): return code == "IRR"


class MyAdapters:
    def register_runtime_adapters(self, registry):
        registry.register(MyGateway.name, MyGateway, metadata={"kind": "payment_provider"})


def get_adapters():
    return MyAdapters()
```

```bash
WG_RUNTIME_ADAPTER_PROVIDERS=wg_commerce.extension:get_extension,mypsp.adapters:get_adapters
```

سپس یک ارائه‌دهنده با `adapter: mypsp.gateway` زیر
`integrations.payments.providers` بیفزایید. `commerce.payment.ir.shaparak_like`
همراه یک نمونهٔ آزمایشی برای توسعه است (وقتی `DEBUG` خاموش است رد می‌شود)؛
`commerce.payment.manual` کارت‌به‌کارت است و فقط فروشنده آن را تأیید می‌کند.

## بررسی یکپارچگی runtime

- مطمئن شوید `public_base_url` به یک سرویس runtime در حال اجرا اشاره می‌کند
- بررسی کنید مقصد runtime به نشانی snapshot پیکربندی‌شده پاسخ موفق می‌دهد
- `wg build` را اجرا کنید و مطمئن شوید داده‌های runtime در `output/data/runtime` هستند
- مطمئن شوید قالب‌های پوسته می‌توانند دادهٔ مجموعهٔ متکی به runtime را مصرف کنند
