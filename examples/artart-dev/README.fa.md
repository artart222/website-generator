# artart.dev (سایت نمونه)

[English](README.md)

نمونهٔ کامل پورتفولیو و وبلاگ آرتین مباشر، [artart.dev](https://artart.dev)،
که با Website Generator امروزی دوباره ساخته شده است: صفحهٔ خانه با بلوک
hero، کارت پروژه‌ها و بلوک فراخوان، فهرست وبلاگ، دو نوشته، قالب همراه
`minimal-blog`، جست‌وجوی سمت کاربر، نقشهٔ سایت و فیدها.

![صفحهٔ خانهٔ بازسازی‌شده](screenshot-home.png)

## ساختن

از ریشهٔ مخزن، بعد از `python scripts/install_editable.py`:

```bash
cd examples/artart-dev
wg build
wg serve --build-first
```

http://127.0.0.1:8000 را برای صفحهٔ خانه،
http://127.0.0.1:8000/blog/project-design/ را برای نوشتهٔ اول و
http://127.0.0.1:8000/blog/building-website-generator/ را برای نوشتهٔ دوم
باز کنید. سایت در `output/` نوشته می‌شود که گیت آن را نادیده می‌گیرد.

## محتوا از کجا آمده

صفحه‌ها همان منبع خود سایت‌اند که از تاریخچهٔ گیت همین مخزن بازیابی شده‌اند
(کامیت `b6f0d27`، ۲۲ مارس ۲۰۲۶، آخرین کامیتی که محتوای پورتفولیو و `output/`
را دارد): `source/index.md`، `source/blogs/post001.md` و
`source/assets/project-screenshot.png`، با متن بدون تغییر. فقط فایل‌های پروژه
تازه‌اند: `config.yaml` با طرح فعلی `version: 2`، قالب‌های Django (پیش‌فرض) و
قالب `minimal-blog` از `wg-themes`؛ `wg-seo` و افزونهٔ فید که آن زمان وجود
نداشتند روشن شده‌اند و `site.base_url` برابر `https://artart.dev` است. سفارشی‌سازی
قالب (`site-theme/`) خالی بود، پس چیزی منتقل نشده است.

## رنگ‌آمیزی کد

`config.yaml` بخش `markdown.highlight` را صریح تعیین می‌کند (`style: default` و
`dark_style: one-dark`). `minimal-blog` از نظر توکن‌هایش پوستهٔ تیره است، پس
خوانندگان `one-dark` را می‌بینند؛ `default` پشتیبان است برای وقتی که پالت
`theme.settings.yaml` روشن شود. ساخت رنگ‌ها را در
`assets/wg/highlight/highlight.css` می‌نویسد و پوسته آن را پیوند می‌دهد، پس
سایت به شیوه‌نامهٔ کد جداگانه نیاز ندارد. نوشتهٔ اول بلوک کد ندارد؛ نوشتهٔ
دوم، Building Website Generator، یک نمونهٔ پایتون رنگ‌آمیزی‌شده دارد تا
رنگ‌ها را روی پوستهٔ تیره ببینید.
