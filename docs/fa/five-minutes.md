# اولین سایت در ۵ دقیقه

[English](../en/five-minutes.md)

این راهنما خط فرمان را نصب می‌کند، یک وبلاگ می‌سازد، آن را بیلد می‌کند و
پیش‌نمایش را باز می‌کند. به پایتون ۳٫۱۲ یا جدیدتر نیاز دارید. به Node.js،
npm یا CDN نیازی نیست.

## نصب

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python scripts/install_editable.py
```

این دستور هفت بسته را نصب می‌کند، از جمله قالب‌های همراه، فروشگاه اختیاری،
runtime سفارش‌ها و استودیو. اگر PyPI کند یا مسدود است، [اجرا در ایران](iran.md)
را ببینید. روش‌های دیگر نصب در [نصب و خط فرمان](install.md) است.

## ساختن یک وبلاگ

```bash
wg init my-site --starter blog
cd my-site
```

این دستور `config.yaml` (نسخهٔ ۲)، صفحهٔ خانه در `source/index.md`، اولین
نوشته در `source/blogs/hello-world.md` و پوشهٔ خالی `site-theme/` را برای
بازنویسی قالب می‌نویسد. برای سایتی فارسی و راست‌به‌چپ با تاریخ شمسی،
`--language fa` را به همان خط `wg init` اضافه کنید.

## بیلد و پیش‌نمایش

```bash
wg build
wg serve --build-first
```

سایت در `output/` نوشته می‌شود. http://127.0.0.1:8000 را باز کنید. جست‌وجو
به‌طور پیش‌فرض روشن است (`search-index.json`). به‌جای `--build-first` از
`wg serve --watch` استفاده کنید تا با هر ذخیره دوباره بیلد شود و مرورگر
بارگذاری شود.

## افزودن یک صفحه

```bash
wg new page "About"
wg build
```

صفحهٔ تازه `source/about.md` است و عنوان از قبل در آن آمده. بعد از بیلد در
http://127.0.0.1:8000/about/ دیده می‌شود. `wg new post "Hello"` به همین روش
یک نوشتهٔ وبلاگ می‌سازد. عنوان‌های فارسی به‌صورت خودکار نامک لاتین می‌گیرند.

## کار بعدی

- تغییر ظاهر: `theme.name` را در `config.yaml` بگذارید (`minimal-blog`،
  `editorial-ledger`، `midnight-zine`، `sunlit-notes` یا `docs-basic`) و
  رنگ‌ها را در `theme.settings.yaml`. [اولین سایت](quickstart.md) را ببینید.
- فروشگاه: `wg init my-shop --starter store` و بعد
  [فروشگاه و runtime](commerce.md) (سبد خرید، کد تخفیف، کارت‌به‌کارت).
- پنل در مرورگر: [استودیو](studio.md)، یا [داکر کامپوز](docker.md) برای
  سایت، runtime و استودیو با یک دستور.
- جست‌وجو، بیلد موازی (`wg build -j auto`)، منبع محتوای بیرونی و موتور
  اختیاری Jinja2 (`build.template_engine: jinja`؛ قالب‌های Django پیش‌فرض
  می‌مانند) در [پیکربندی](configuration.md) است.
- چند سایت روی یک سرور، و انتقال دادهٔ موجود با `assign_site_data`، در
  [انتشار](deploy.md#چند-سایت-روی-یک-سرور) است.
