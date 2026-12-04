# ساختن پوسته‌های سفارشی

[English](creating-themes.md)

این آموزش نشان می‌دهد چطور برای Website Generator یک پوستهٔ سفارشی بسازید.

## ساختار پوسته

پوسته‌های خودتان در پوشهٔ `themes/` پروژه هستند (پوسته‌های همراه در بستهٔ
`wg-themes` می‌آیند). هر پوسته پوشه‌ای است با این محتوا:

```
themes/my-theme/
├── theme.yaml             # Theme metadata
├── layouts/               # Template layouts
│   ├── document.html
│   └── page.html
├── partials/              # Reusable template parts
│   ├── header.html
│   └── footer.html
├── styles/                # CSS files
│   └── main.css
└── blocks/                # Content blocks
    └── hero.html
```

## گام ۱: ساختن پوشهٔ پوسته

```bash
mkdir themes/my-theme
cd themes/my-theme
```

## گام ۲: ساختن مانیفست

فایل `theme.yaml` را بسازید:

```yaml
name: my-theme
version: 1.0.0
description: My custom theme
author: Your Name

layouts:
  - document
  - page

partials:
  - header
  - footer
  - navigation

blocks:
  - hero
  - content
  - sidebar

styles:
  - main.css
```

## گام ۳: ساختن چیدمان‌ها

چیدمان‌ها ساختار کلی صفحه را تعریف می‌کنند. `lang` و `dir` را از تنظیمات سایت بگیرید تا سایت‌های فارسی راست‌به‌چپ نمایش داده شوند.

`layouts/document.html`:
```html
<!DOCTYPE html>
<html lang="{{ site_language }}" dir="{{ site_direction }}">
<head>
    <title>{{ page.title }}</title>
    {% include 'partials/header.html' %}
</head>
<body>
    {% include 'partials/navigation.html' %}
    <main>
        {% block content %}{% endblock %}
    </main>
    {% include 'partials/footer.html' %}
</body>
</html>
```

`layouts/page.html`:
```html
{% extends 'layouts/document.html' %}

{% block content %}
<div class="page">
    <h1>{{ page.title }}</h1>
    <div class="content">
        {{ page.processed_content }}
    </div>
</div>
{% endblock %}
```

## گام ۴: ساختن partialها

partialها اجزای بازاستفاده‌پذیرند.

`partials/header.html`:
```html
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/styles/main.css">
```

`partials/navigation.html`:
```html
<nav>
    <ul>
        {% for item in site.navigation_items %}
        <li><a href="{{ item.url }}">{{ item.title }}</a></li>
        {% endfor %}
    </ul>
</nav>
```

## گام ۵: ساختن بلوک‌ها

بلوک‌ها محتوای ساخت‌یافته را رندر می‌کنند.

`blocks/hero.html`:
```html
<section class="hero">
    <h1>{{ block.title }}</h1>
    <p>{{ block.text }}</p>
</section>
```

## گام ۶: افزودن سبک‌ها

`styles/main.css`:
```css
body {
    font-family: Arial, sans-serif;
    margin: 0;
    padding: 0;
}

.hero {
    background: #f0f0f0;
    padding: 2rem;
    text-align: center;
}

nav ul {
    list-style: none;
    display: flex;
    gap: 1rem;
    padding: 1rem;
    background: #333;
    margin: 0;
}

nav a {
    color: white;
    text-decoration: none;
}
```

## گام ۷: استفاده از پوسته

`config.yaml` را به‌روز کنید:

```yaml
theme:
  name: my-theme
```

## گام ۸: آزمودن پوسته

```bash
wg build
wg serve --build-first
```

## قابلیت‌های پیشرفته

### تنظیمات پوسته

تنظیمات قابل سفارشی‌سازی را در `theme.yaml` بیفزایید:

```yaml
settings:
  - name: primary_color
    type: string
    default: "#007bff"
  - name: font_size
    type: number
    default: 16
```

دسترسی در قالب‌ها:
```html
<style>
body { color: {{ theme.settings.primary_color }}; }
</style>
```

### جایگزینی‌های محلی

فایل‌های پوسته را به‌صورت محلی در `site-theme/` جایگزین کنید:

```bash
wg theme eject partials/header.html
# Edit site-theme/partials/header.html
```

### سامانهٔ بلوک

از بلوک‌ها در محتوا استفاده کنید:

```md
---
blocks:
  - type: hero
    content:
      title: Welcome
      text: Hello world
---

Regular content here.
```

## بهترین روش‌ها

1. از HTML معنایی استفاده کنید
2. چیدمان‌ها را انعطاف‌پذیر بسازید
3. پیش‌فرض‌های خوب فراهم کنید
4. گزینه‌های سفارشی‌سازی را مستند کنید
5. با انواع مختلف محتوا بیازمایید
6. CSS را ماژولار نگه دارید
7. برای سفارشی‌سازی از تنظیمات پوسته استفاده کنید
