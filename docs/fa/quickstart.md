# اولین سایت

[English](../en/quickstart.md)

راهنمای کوتاه و زمان‌بندی‌شده از کلون تا پیش‌نمایش در
[اولین سایت در ۵ دقیقه](five-minutes.md) است.

## ساختن پروژه

```bash
wg init my-site
cd my-site
```

پروژهٔ آغازین شامل `config.yaml`، `theme.settings.yaml`، صفحهٔ اصلی در
`source/index.md`، اولین نوشته در `source/blogs/` و پوشهٔ خالی
`site-theme/` برای تغییرات خودتان است.

## بیلد و پیش‌نمایش

```bash
wg build
wg serve --watch
```

نشانی http://127.0.0.1:8000 را باز کنید. هر ذخیره فقط صفحه‌های تغییرکرده را
دوباره می‌سازد و زبانه‌های باز مرورگر را تازه می‌کند. `--full` همه‌چیز را
دوباره می‌سازد و `--poll` وقتی رویدادهای فایل‌سیستم در دسترس نیست، بررسی
دوره‌ای را اجباری می‌کند.

پیش از انتشار، سایت ساخته‌شده را برای پیوندهای شکسته و تصویرهای گم‌شده بررسی کنید:

```bash
wg check
```

اگر خطایی پیدا کند با کد خروج غیرصفر تمام می‌شود، پس در CI هم کار می‌کند
(بخش [انتشار](deploy.md#بررسی-پیش-از-انتشار) را ببینید).

## نوشتن محتوا

صفحه‌ها Markdown با front matter به زبان YAML هستند:

```markdown
---
title: About us
description: Who we are and how we work.
---

# About us

We make handmade tea trays in Isfahan.
```

`wg new page "About"` و `wg new post "Hello World"` فایل را با front matter
آماده می‌سازند. برای عنوان‌های فارسی، نامک (slug) لاتین خودکار ساخته می‌شود.

صفحه‌های سند زمان مطالعه را بر پایهٔ ۲۰۰ واژه در دقیقه و با گرد کردن
به بالا، برای متن‌های فارسی و انگلیسی نشان می‌دهند. برای تعیین دستی زمان،
یک عدد صحیح مثبت مانند `reading_time: 8` در front matter بگذارید.
در قالب‌های سفارشی، `page_reading_time` زمان را به دقیقه می‌دهد و برای
صفحهٔ بدون متن خالی است.

## تغییر ظاهر

قالب را در `config.yaml` (کلید `theme.name`) انتخاب کنید: `minimal-blog`،
`editorial-ledger`، `midnight-zine`، `sunlit-notes` یا `docs-basic`. رنگ‌ها
و فونت‌ها در `theme.settings.yaml` هستند. این قالب‌ها همراه بستهٔ `wg-themes`
نصب می‌شوند، پس پروژه به پوشهٔ `themes/` نیازی ندارد؛ قالبی که در
`themes/<name>/` بگذارید بر قالب همراه با همان نام مقدم است. برای تغییر یک قالب، آن را با
`wg theme eject partials/header.html` به `site-theme/` کپی و نسخهٔ کپی را ویرایش کنید.
