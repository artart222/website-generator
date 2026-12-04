# نصب و خط فرمان

[English](../en/install.md)

## پیش‌نیازها

- پایتون ۳٫۱۲ یا جدیدتر (نسخه‌های ۳٫۱۲، ۳٫۱۳ و ۳٫۱۴ روی لینوکس و ویندوز تست می‌شوند).
- گیت، فقط برای کلون کردن مخزن و برای `wg deploy` به Pages.
- برای ساختن سایت به Node.js، npm یا CDN نیازی نیست.

## نصب از مخزن

```bash
git clone https://github.com/artart222/website-generator.git
cd website-generator
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
python scripts/install_editable.py
```

این دستور هفت بسته (`wg-contracts`، `wg-themes`، `wg-core`، `wg-runtime`،
`wg-commerce`، `wg-studio` و خط فرمان `website-generator`) را به‌صورت editable نصب می‌کند. اگر PyPI
کند یا مسدود است، اول pip را به یک آینه وصل کنید ([اجرا در ایران](iran.md) را ببینید).

بیرون از مخزن، نصب پیش‌فرض فقط سازندهٔ سایت استاتیک است؛ فروشگاه
(`wg-commerce`)، runtime سفارش‌ها (`wg-runtime`) و استودیو (`wg-studio`) بسته‌های اختیاری‌اند.
بسته‌های اختیاری:

```bash
pip install website-generator                 # generator + CLI only (blog, docs, portfolio)
pip install "website-generator[commerce]"     # + shop pages, prices, cart and checkout
pip install "website-generator[runtime]"      # + the order runtime (Django service)
pip install "website-generator[studio]"       # + the self-hosted web panel
pip install "website-generator[all]"          # everything
pip install "wg-core[watch]"     # file-system events for live reload
pip install "wg-runtime[postgres,server]"   # PostgreSQL driver and gunicorn
```

## دستورها

```bash
wg init my-site --starter blog   # blog, docs, portfolio; store, store-ir-payments need [commerce]
wg build                         # build into output/
wg serve --watch                 # preview with live reload
wg new page "About"
wg new post "Hello World"
wg theme create my-theme
wg deploy --list                 # publish targets from config.yaml
wg runtime django                # the commerce runtime on :8787
wg studio                        # the web panel on :8790/studio/
```

همهٔ دستورها گزینهٔ `--config path/to/config.yaml` را می‌پذیرند.
`wg --help` و `wg <command> --help` همهٔ گزینه‌ها را نشان می‌دهند.

## بررسی نصب

```bash
wg --help
python -m pytest
```
