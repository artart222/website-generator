# استودیو (پنل وب)

[English](../en/studio.md)

استودیو یک پنل وب برای گرداندن سایت از داخل مرورگر است: نوشتن مطلب و
صفحه، مدیریت محصول و سفارش، تغییر قالب، بیلد، انتشار و دانلود نسخهٔ
پشتیبان. روی کامپیوتر یا سرور خودتان اجرا می‌شود (خودمیزبان)، به‌طور
پیش‌فرض فارسی است و می‌توان آن را انگلیسی کرد، و فقط یک حساب مالک دارد.
هر کاری که انجام می‌دهد از همان کدی می‌گذرد که خط فرمان `wg` استفاده
می‌کند، پس خط فرمان کنار آن همچنان کار می‌کند.

## نصب

استودیو یک بستهٔ اختیاری است و به فروشگاه نیازی ندارد: نصبی که فقط
وبلاگ دارد بدون `wg-commerce` هم پنل را می‌گیرد.

```bash
pip install "website-generator[studio]"
# shop + order runtime + studio
pip install "website-generator[all]"
```

در نسخهٔ گرفته‌شده از مخزن، `python scripts/install_editable.py` بستهٔ
`wg-studio` را همراه بقیهٔ بسته‌ها نصب می‌کند.

## اجرا روی کامپیوتر خودتان

```bash
cd my-site
wg studio create-owner owner   # asks for the password
wg studio                      # http://127.0.0.1:8790/studio/
```

`wg studio` اول پایگاه دادهٔ استودیو را می‌سازد (SQLite در
`my-site/.wg-studio/`) و بعد پنل را با سرور توسعهٔ جنگو فقط روی
`127.0.0.1` اجرا می‌کند. با `--site`، `--host` و `--port` پوشه و نشانی
عوض می‌شود؛ `wg studio check` فقط پایگاه داده را می‌سازد و بررسی‌های
جنگو را اجرا می‌کند. پوشهٔ `.wg-studio/` را به `.gitignore` اضافه کنید.

اگر runtime سفارش‌ها (`website-generator[runtime]`) نصب باشد، خود runtime
استودیو را در `/studio/` ارائه می‌دهد و بخش‌های فروشگاه هم نمایش داده
می‌شوند؛ داکر کامپوز به سرویس جداگانه‌ای نیاز ندارد.

## حساب مالک

در این نسخه فقط یک نقش وجود دارد: مالک. فقط کاربر فعالِ عضو گروه
`studio_owner` (یا ابرکاربر) می‌تواند وارد شود؛ هر حساب دیگری پیام «این
حساب اجازهٔ استفاده از استودیو را ندارد.» را می‌بیند. مالک را با خط فرمان
یا روی سرور با دستور مدیریتی بسازید:

```bash
export WG_STUDIO_OWNER_PASSWORD_FILE=/run/secrets/studio_owner_password
python -m wg_studio.manage create_studio_owner owner
```

گذرواژه از `WG_STUDIO_OWNER_PASSWORD` یا `WG_STUDIO_OWNER_PASSWORD_FILE`
خوانده می‌شود یا در ترمینال پرسیده می‌شود. هرگز در فایل یا مخزن نوشته
نمی‌شود و قواعد گذرواژهٔ جنگو اعمال می‌شود. هر تغییری در پنل یک فرم POST
با توکن CSRF است؛ خروج هم POST است.

## زبان و جهت

پنل با فارسی و راست‌به‌چپ شروع می‌شود (`<html lang="fa" dir="rtl">`).
کلید زبان در سربرگ آن را انگلیسی (چپ‌به‌راست) می‌کند و انتخاب را در یک
کوکی نگه می‌دارد؛ زبان مرورگر نادیده گرفته می‌شود تا پیش‌فرض فارسی بماند.
`WG_STUDIO_LANGUAGE=en` انگلیسی را پیش‌فرض می‌کند. همهٔ متن‌های پنل با
gettext ترجمه می‌شوند؛ فهرست فارسی در
`packages/wg-studio/wg_studio/locale/fa/LC_MESSAGES/django.po` است و
`python scripts/studio_messages.py --check` وقتی رشته‌ای ترجمه نداشته باشد
شکست می‌خورد.

## تنظیمات

همهٔ تنظیمات متغیر محیطی‌اند؛ رازها هرگز در فایل ذخیره نمی‌شوند.

| متغیر | پیش‌فرض | معنا |
|---|---|---|
| `WG_STUDIO_SITE_DIR` | پوشهٔ `WG_CONFIG_PATH`، وگرنه پوشهٔ جاری | سایتی که استودیو ویرایش می‌کند. |
| `WG_STUDIO_CONFIG` | `config.yaml` در پوشهٔ سایت | فایل پیکربندی سایت. |
| `WG_STUDIO_DATA_DIR` | `<site>/.wg-studio` | پایگاه دادهٔ استودیو و گزارش بیلدها. |
| `WG_STUDIO_DATABASE_URL` | SQLite در پوشهٔ داده | پایگاه دادهٔ استودیوی مستقل (runtime پایگاه خودش را دارد). |
| `WG_STUDIO_LANGUAGE` | `fa` | زبان پیش‌فرض پنل. |
| `WG_STUDIO_TIME_ZONE` | `Asia/Tehran` | منطقهٔ زمانی تاریخ‌های پنل. |
| `WG_STUDIO_ENABLED` | `True` | با `False` runtime مسیر `/studio/` را اضافه نمی‌کند. |
| `DJANGO_SECRET_KEY` / `DJANGO_SECRET_KEY_FILE` | ندارد | بیرون از `DJANGO_DEBUG=True` الزامی است. |
