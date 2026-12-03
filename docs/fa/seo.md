# سئو

[English](../en/seo.md)

## چه چیزهایی ساخته می‌شود

با فعال بودن افزونهٔ `wg-seo` (در همهٔ پروژه‌های آغازین فعال است) هر صفحه
عنوان، توضیح متا، نشانی canonical همراه با `base_path`، تگ‌های Open Graph و
کارت توییتر، `og:locale` و جایگزین‌های `hreflang` و JSON-LD می‌گیرد:
`WebSite` در صفحهٔ اصلی، `BlogPosting` برای نوشته‌ها، `Product` با `Offer`
(قیمت به ریال) وقتی `wg-commerce` فعال است، و `BreadcrumbList`. بیلد همچنین
`robots.txt` را با اشاره به نقشهٔ سایت می‌نویسد.

## تنظیمات کل سایت

```yaml
seo:
  title_template: "{title} | {site}"
  default_description: Handmade gifts from small workshops.
  default_image: /assets/share.png
  twitter: {site: "@handle"}
  alternates: {en: "https://en.example.com"}
  robots: {disallow: ["/drafts/"]}
```

## تنظیمات هر صفحه

```yaml
---
title: Saffron gift box
description: Pure Qaenat saffron in a hand-painted box.
image: /assets/saffron.jpg
translations: {en: /en/saffron-gift-box/}
seo: {title: Saffron gift box, type: product}
noindex: false
---
```

`noindex: true` تگ noindex را اضافه می‌کند و صفحه را از نقشهٔ سایت بیرون می‌گذارد.

## در قالب خودتان

همه‌چیز را با یک خط در `base.html` چاپ کنید:

```django
{% if seo_head %}{{ seo_head|safe }}{% else %}<title>{{ page.title }}</title>{% endif %}
```
