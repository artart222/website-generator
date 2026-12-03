# فروشگاه و runtime

[English](../en/commerce.md)

## اجزا چطور کنار هم قرار می‌گیرند

صفحه‌های فروشگاه استاتیک هستند: محصولات فایل‌های Markdown (یا تصویری از
runtime) هستند و سبد خرید، دکمهٔ پرداخت و وضعیت سفارش اسکریپت‌های کوچکی
روی صفحه‌اند. پرداخت با runtime کار می‌کند؛ سرویسی با جنگو که پایگاه‌دادهٔ
سفارش‌ها، درگاه‌های پرداخت و پنل مدیریت را دارد. سایت استاتیک و runtime
می‌توانند روی میزبان‌های جدا باشند.

## صفحهٔ محصول

```yaml
---
title: Copper Tea Tray
sku: COPPER-TRAY-01
price: 3290000
currency: IRR
availability: in_stock
---
```

قیمت‌ها به ریال هستند و در سایت فارسی با ارقام فارسی نمایش داده می‌شوند.

## فروشگاه اختیاری است

`wg-core` چیزی از قیمت، سبد خرید یا پرداخت نمی‌داند. هر چیزی که به فروشگاه
مربوط است از افزونهٔ `wg-commerce` می‌آید که با افزودن `wg-commerce` به
`extensions.enabled` روشن می‌شود. بدون آن، سایت وبلاگ، مستندات یا نمونه‌کار
مثل قبل ساخته می‌شود. وقتی روشن باشد:

- صفحه‌های محصول کلیدهای `page_price`، `page_compare_price`،
  `page_price_display`، `page_compare_price_display`، `page_currency` و
  `page_availability_label` را می‌گیرند (از front matter یا مدل محصول)؛
- فهرست‌های مجموعه، برچسب و دسته روی کارت محصول قیمت، وضعیت موجودی و پیوند
  «خرید» را نشان می‌دهند؛
- مجموعهٔ `runtime_catalog` (محصولات از تصویر کاتالوگ runtime) به صفحه‌های
  محصول تبدیل می‌شود. بدون `wg-commerce` این مجموعه خالی می‌ماند و بیلد یک
  هشدار ثبت می‌کند؛
- قالب `product` و اسکریپت‌های سبد خرید، پرداخت و وضعیت سفارش همراه افزونه
  می‌آیند، پس هر تمی می‌تواند صفحهٔ محصول نشان دهد (تم می‌تواند
  `layouts/product.html` خودش را داشته باشد). بدون `wg-commerce`، صفحه‌های محصول
  با قالب `document` تم ساخته می‌شوند؛
- `wg init my-shop --starter store` (یا `store-ir-payments`) یک سایت فروشگاهی
  می‌سازد. این starterها همراه `wg-commerce` می‌آیند؛ starterهای وبلاگ، مستندات
  و نمونه‌کار هیچ تنظیم فروشگاه، runtime یا پرداختی ندارند.

فروشگاه را با `pip install "website-generator[commerce]"` نصب کنید (و runtime
را با `[runtime]`)؛ `pip install website-generator` ساده هیچ‌کدام را ندارد.

## اجرای runtime به‌صورت محلی

```bash
wg runtime django
```

یا با راه‌اندازی دستی پنل مدیریت:

```bash
cd packages/wg-runtime
python wg_runtime/manage.py migrate
python wg_runtime/manage.py createsuperuser
python wg_runtime/manage.py bootstrap_runtime_roles
python wg_runtime/manage.py runserver 127.0.0.1:8787
```

پنل مدیریت در http://127.0.0.1:8787/admin/ است. برای محیط واقعی از
[داکر کامپوز](docker.md) استفاده کنید که PostgreSQL، gunicorn و nginx را اضافه می‌کند.

## پرداخت

`integrations.payments` در `config.yaml` فهرست درگاه‌ها است. درگاه نمایشی
(`commerce.payment.ir.shaparak_like`) فقط در حالت توسعه یا با
`WG_ALLOW_MOCK_PAYMENTS=True` کار می‌کند. کارت‌به‌کارت (`commerce.payment.manual`)
راهنمای شما را در صفحهٔ سفارش نشان می‌دهد و فروشنده پرداخت را در پنل تأیید
می‌کند. بازگشت از درگاه باید با `WG_PAYMENT_CALLBACK_SECRET` امضا شده باشد.
