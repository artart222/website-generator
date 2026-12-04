# راهنمای مهاجرت

[English](MIGRATION_GUIDE.md)

این راهنما به شما کمک می‌کند پیکربندی‌ها و روش‌های ساخت قدیمی سایت را به نسخهٔ کنونی تولیدکننده منتقل کنید.

## نسخه‌های پشتیبانی‌شدهٔ پیکربندی

- برای سایت‌های تازه `version: 2` **الزامی** است.
- پیکربندی‌های تخت نسخهٔ ۱ دیگر خودکار تبدیل نمی‌شوند؛ آن‌ها را به ساختار تودرتوی زیر منتقل کنید.

## چه چیزی تغییر کرده

تولیدکننده از یک ساختار پیکربندی تودرتو با بخش‌های صریح `site`، `content`، `theme` و `build` استفاده می‌کند.

کلیدهای تخت قدیمی مانند `output_directory`، `template_dirs` و `frontend` در سطح بالا **پذیرفته نمی‌شوند**. به‌جای آن‌ها از مسیرهای تودرتو استفاده کنید (مثلاً `build.output_directory`).

## مهاجرت یک فایل پیکربندی موجود

1. فیلد `version` در ریشه را به `2` تغییر دهید:

```yaml
version: 2
```

2. فرادادهٔ سایت را به `site` ببرید:

```yaml
site:
  name: My Site
  base_url: https://example.com
  description: Content-driven storefront and blog
```

3. تنظیمات محتوا را به `content` ببرید:

```yaml
content:
  source_directory: ./source
  collections:
    blog:
      path: ./source/blogs
      type: blog
      route:
        prefix: blog
```

4. پیکربندی پوسته را به `theme` ببرید:

```yaml
theme:
  name: minimal-blog
  settings: ./theme.settings.yaml
  site_theme_dir: ./site-theme
```

5. تنظیمات سطح ساخت را زیر `build` نگه دارید:

```yaml
build:
  output_dir: ./output
  static_dir: ./static
```

## مهاجرت یکپارچگی با runtime

اگر پروژهٔ شما از کاتالوگ‌های متکی به runtime یا مقصدهای runtime استفاده می‌کند، مطمئن شوید این بخش‌ها زیر `runtime:` تعریف شده‌اند و به نام‌های درست مقصد اشاره می‌کنند.

نمونهٔ پیکربندی snapshot کاتالوگ runtime:

```yaml
runtime:
  targets:
    - name: commerce-api
      type: django_service
      public_base_url: http://localhost:8787
  catalog_snapshot:
    enabled: true
    target: commerce-api
    url_path: /catalog/snapshot
    output_dir: ./output/data/runtime
```

## اعتبارسنجی پیکربندی منتقل‌شده

- `wg build` را روی سیستم خودتان اجرا کنید.
- مطمئن شوید سایت بدون هشدار ساخته می‌شود.
- بررسی کنید جایگزین‌های پوسته هنوز از `site-theme/` خوانده می‌شوند.
- مطمئن شوید مسیرهای `content.collections` هنوز به مسیرهای خروجی مورد انتظار می‌رسند.

## رفع اشکال

- اگر صفحه‌ها رندر نمی‌شوند، بررسی کنید مقدارهای `layout` هنوز با نام چیدمان‌های پوستهٔ فعال یکی باشند.
- اگر فایل‌های ایستا گم شده‌اند، درستی `theme.settings.yaml` و `site_theme_dir` را بررسی کنید.
- اگر محتوای runtime نیست، مطمئن شوید `runtime.targets` و `catalog_snapshot.target` با هم هماهنگ‌اند.
