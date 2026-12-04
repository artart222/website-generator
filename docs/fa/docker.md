# داکر کامپوز (Docker Compose)

[English](../en/docker.md)

دستور `docker compose up` دو ایمیج می‌سازد و کل مجموعه را بالا می‌آورد:

| سرویس      | چیست                                                     | نشانی                            |
|------------|----------------------------------------------------------|----------------------------------|
| `web`      | nginx که سایت استاتیک ساخته‌شده را سرو می‌کند           | http://localhost:8000            |
| `web`      | همان nginx که درخواست‌ها را به runtime می‌فرستد (پرداخت و پنل) | http://localhost:8787/admin/     |
| `web`      | همان nginx که استودیو (پنل مالک) را ارائه می‌دهد          | http://localhost:8787/studio/    |
| `runtime`  | runtime فروشگاه با جنگو (gunicorn)                       | (پشت nginx)                      |
| `postgres` | PostgreSQL 17، پایگاه‌داده پیش‌فرض                        | (فقط داخلی)                      |
| `init`     | کار یک‌باره که رازهای (secret) ناموجود را می‌سازد و تمام می‌شود |                                  |

سایتی که در پوشهٔ ساخت است (به‌طور پیش‌فرض `config.yaml`) هنگام ساخت
ایمیج با `wg build` ساخته می‌شود و فایل‌های استاتیک داخل ایمیج `web`
قرار می‌گیرند. بعد از تغییر محتوا دوباره بسازید: `docker compose up --build`.

## شروع سریع

```bash
docker compose up -d --build
docker compose exec runtime cat /var/lib/wg-secrets/admin_password
```

سایت در http://localhost:8000 و پنل در http://localhost:8787/admin/ است
(کاربر `admin` و رمزی که دستور بالا نشان می‌دهد). استودیو در
http://localhost:8787/studio/ است و در نخستین اجرا کد راه‌اندازی می‌خواهد
([استودیو در کامپوز](#استودیو-در-کامپوز) را ببینید).

## رازها (Secrets)

هیچ مقدار محرمانه‌ای در `compose.yaml` یا ایمیج‌ها نوشته نشده است. در
اولین اجرا سرویس `init` مقدارهای تصادفی را در ولوم `secrets` می‌نویسد:
کلید جنگو، راز امضای بازگشت پرداخت، رمز Postgres، رمز اولین مدیر و کد
یک‌بارمصرف راه‌اندازی استودیو. این
مقدارها به‌صورت مسیرهای `*_FILE` به کانتینرها داده می‌شوند و با ری‌استارت
از بین نمی‌روند. برای استفاده از مقدار خودتان، خود متغیر (مثلاً
`DJANGO_SECRET_KEY`) را در محیط runtime تنظیم کنید؛ مقدار مستقیم بر فایل
مقدم است.

رمز SMTP برای ایمیل‌های سفارش ساخته نمی‌شود: آن را یک بار در فایل
`smtp_password` در همین ولوم بنویسید (هرگز در `.env` یا مخزن نمی‌رود):

```bash
docker compose run --rm -T --entrypoint sh init -c 'cat > /var/lib/wg-secrets/smtp_password' < smtp-password.txt
```

دستور `docker compose down -v` ولوم‌ها را، از جمله پایگاه‌داده و رازها، پاک می‌کند.

## تنظیمات (فایل `.env` کنار `compose.yaml`)

| متغیر | پیش‌فرض | معنی |
|---|---|---|
| `WG_WEB_PORT` / `WG_RUNTIME_PORT` | `8000` / `8787` | پورت‌های منتشرشده |
| `WG_SITE_CONFIG` | `config.yaml` | پیکربندی سایتی که ساخته می‌شود، نسبت به مخزن |
| `WG_SITE_ORIGIN` | `http://localhost:8000` | مبدئی که اجازهٔ فراخوانی runtime را دارد (CORS) |
| `WG_RUNTIME_ORIGIN` | `http://localhost:8787` | مبدأ پنل مدیریت (CSRF) |
| `WG_ALLOWED_HOSTS` | `localhost,127.0.0.1` | نام‌های میزبانی که runtime پاسخ می‌دهد |
| `WG_DATABASE_URL` | `postgres://wg@postgres:5432/wg` | پایگاه‌داده؛ رمز از ولوم رازها می‌آید |
| `WG_HTTPS` | `False` | پشت HTTPS مقدار `True`: کوکی امن و هدایت به HTTPS |
| `WG_BEHIND_TLS_PROXY` | `False` | `True` وقتی پراکسی جلویی TLS را باز می‌کند |
| `WG_ALLOW_MOCK_PAYMENTS` | `False` | اجازهٔ درگاه پرداخت نمایشی |
| `WG_RUNTIME_LANGUAGE` | `fa` | زبان پنل (`fa` یا `en`) |
| `WG_ADMIN_LOGIN_MAX_FAILURES` / `WG_ADMIN_LOGIN_IP_MAX_FAILURES` | `5` / `20` | محدودیت ورود پنل؛ [محدودیت ورود به پنل مدیریت](commerce.md#محدودیت-ورود-به-پنل-مدیریت) را ببینید |
| `WG_ADMIN_LOGIN_WINDOW` / `WG_ADMIN_LOGIN_LOCKOUT` | `900` / `900` | بازهٔ شمارش / مدت قفل (ثانیه) |
| `WG_EMAIL_NOTIFICATIONS` | `False` | ایمیل‌های سفارش؛ [ایمیل‌های سفارش](commerce.md#ایمیل‌های-سفارش) را ببینید |
| `WG_EMAIL_SELLER` / `WG_EMAIL_FROM` | (خالی) | نشانی‌های شما و فرستنده |
| `WG_SMTP_HOST` / `WG_SMTP_PORT` / `WG_SMTP_USER` | (خالی) / `587` | سرور SMTP؛ رمز، راز `smtp_password` است (بخش رازها) |
| `WG_SMTP_SSL` / `WG_SMTP_STARTTLS` | `False` / `True` | TLS از ابتدا (پورت ۴۶۵) یا STARTTLS |
| `WG_STUDIO_ENABLED` | `True` | با `False` استودیو خاموش می‌شود |
| `WG_STUDIO_LANGUAGE` / `WG_STUDIO_TIME_ZONE` | `fa` / `Asia/Tehran` | زبان استودیو و منطقهٔ زمانی تاریخ‌هایش |
| `WG_STUDIO_LOGIN_MAX_FAILURES` / `WG_STUDIO_LOGIN_IP_MAX_FAILURES` | `5` / `20` | محدودیت ورود استودیو؛ [استودیو](studio.md#محدودیت-ورود) را ببینید |
| `WG_MEDIA_MAX_BYTES` | `5242880` | بزرگ‌ترین تصویر بارگذاری‌شده (استودیو و پنل مدیریت)؛ [استودیو](studio.md#تصویرها) را ببینید |
| `COMPOSE_PROFILES` | (خالی) | با `worker`، Redis و Celery هم اجرا می‌شوند |

### SQLite به‌جای Postgres

```bash
WG_DATABASE_URL=sqlite:////var/lib/wg/data/db.sqlite3
```

فایل پایگاه‌داده در ولوم `runtime-data` است. کانتینر `postgres` همچنان
اجرا می‌شود ولی استفاده نمی‌شود. خروجی حسابداری
(`accounting/accounting-export.jsonl`) هم در همین ولوم نوشته می‌شود
(`WG_RUNTIME_DATA_DIR=/var/lib/wg/data`)، هرگز در سایت منتشرشده.

### Redis و Celery

```bash
COMPOSE_PROFILES=worker
WG_CELERY_EAGER=False
```

بدون این پروفایل، رویدادهای یکپارچه‌سازی داخل همان درخواست وب اجرا می‌شوند
(`CELERY_TASK_ALWAYS_EAGER`) که برای فروشگاه کوچک کافی است.

## ساخت در ایران (بدون PyPI و Docker Hub)

ایمیج‌ها هیچ‌وقت بستهٔ npm، فونت یا چیزی از CDN یا گیت‌هاب دانلود نمی‌کنند.
تنها دانلودها ایمیج‌های پایه و wheelهای پایتونِ نسخه‌ثابت در
`docker/requirements.txt` هستند. هر دو را می‌توان از آینه (mirror) یا از
فایل‌هایی که با خود می‌آورید گرفت:

1. **ایمیج‌های پایه از آینهٔ رجیستری.** متغیرهای ایمیج را به آینه‌ای که از
   سرورتان در دسترس است بدهید، مثلاً:

   ```bash
   WG_PYTHON_IMAGE=<mirror>/library/python:3.13-slim-bookworm
   WG_NGINX_IMAGE=<mirror>/library/nginx:1.28-alpine
   WG_POSTGRES_IMAGE=<mirror>/library/postgres:17-alpine
   WG_REDIS_IMAGE=<mirror>/library/redis:7.4-alpine
   ```

   یا `registry-mirrors` را در `daemon.json` داکر تنظیم کنید، یا ایمیج‌ها را
   جای دیگری با `docker save` ذخیره و روی سرور با `docker load` بارگذاری کنید.

2. **wheelهای پایتون از آینهٔ محلی PyPI.**

   ```bash
   PIP_INDEX_URL=https://pypi.mirror.example/simple
   PIP_TRUSTED_HOST=pypi.mirror.example   # فقط برای آینهٔ HTTP ساده
   ```

3. **کاملاً آفلاین.** روی هر سیستمی که به PyPI دسترسی دارد:

   ```bash
   python scripts/download_wheelhouse.py              # سرور linux/amd64
   python scripts/download_wheelhouse.py --arch arm64 # سرور linux/arm64
   ```

   مخزن را (همراه `docker/wheelhouse/*.whl`) به سرور منتقل کنید. وقتی
   wheelhouse پر باشد، ساخت با `pip --no-index` انجام می‌شود و برای
   بسته‌های پایتون به شبکه نیازی ندارد.

## پرداخت روی میزبان استاتیک (GitHub یا Cloudflare Pages)

سایتی که روی Pages منتشر می‌شود سرور ندارد، پس runtime (پرداخت، وضعیت
سفارش، پنل) باید روی مبدأ جداگانه‌ای اجرا شود؛ معمولاً یک VPS داخل ایران.
این مجموعه را روی VPS اجرا کنید، سپس:

- `public_base_url` مربوط به runtime را در `config.yaml` به نشانی VPS
  بدهید (مثلاً `https://shop-api.example.ir`) و سایت را دوباره بسازید؛
- `WG_SITE_ORIGIN` را مبدأ Pages بگذارید (مثلاً `https://you.github.io`)
  تا مرورگر بتواند runtime را صدا بزند؛
- برای VPS مقدارهای `WG_RUNTIME_ORIGIN`، `WG_ALLOWED_HOSTS` و `WG_HTTPS=True` را تنظیم کنید.

## استودیو در کامپوز

استودیو، پنل وب مالک سایت، بخشی از همان `docker compose up` ساده است:
runtime آن را در http://localhost:8787/studio/ ارائه می‌دهد. برای خاموش
کردنش در `.env` مقدار `WG_STUDIO_ENABLED=False` را بگذارید.

**نخستین اجرا.** استودیو هنوز مالکی ندارد، پس یک صفحهٔ راه‌اندازی نشان
می‌دهد. کد یک‌بارمصرف راه‌اندازی را از ولوم رازها بخوانید، به
http://localhost:8787/studio/setup/ بروید، کد را وارد کنید و نام کاربری و
گذرواژهٔ مالک را انتخاب کنید (دست‌کم ۱۰ نویسه؛ قواعد گذرواژهٔ جنگو اعمال
می‌شود). مالک ساخته می‌شود و وارد می‌شود و صفحهٔ راه‌اندازی برای همیشه بسته
می‌شود: وقتی مالکی وجود داشته باشد کد دیگر کار نمی‌کند. کدهای نادرست
ورود ناموفق حساب می‌شوند، پس نمی‌توان کد را حدس زد. لاگ runtime تا وقتی
مالکی ساخته نشده، در هر اجرا همین راهنما را تکرار می‌کند.

```bash
docker compose exec runtime cat /var/lib/wg-secrets/studio_setup_code
```

برای ساختن یا بازنشانی مالک از خط فرمان (گذرواژه پرسیده می‌شود و هرگز
آرگومان فرمان نیست)، این را اجرا کنید:
`docker compose exec runtime python -m wg_runtime.container manage create_studio_owner owner`.

**قفل شدن ورود.** پس از ورودهای ناموفق زیاد، استودیو یا پنل مدیریت ۱۵
دقیقه ورود را رد می‌کند ([استودیو](studio.md#محدودیت-ورود) و
[محدودیت ورود به پنل مدیریت](commerce.md#محدودیت-ورود-به-پنل-مدیریت) را
ببینید). صبر کنید یا قفل را روی سرور بردارید:

```bash
docker compose exec runtime python -m wg_runtime.container manage studio_unlock --all
docker compose exec runtime python -m wg_runtime.container manage admin_unlock --all
```

با `--user NAME` یا `--ip ADDRESS` به جای همه فقط یک قفل برداشته می‌شود.
گذرواژهٔ فراموش‌شده با `create_studio_owner` (استودیو) یا `changepassword`
(پنل مدیریت) از طریق همان فرمان `manage` بازنشانی می‌شود.

منبع سایت و سایت منتشرشده در ولوم‌های `site-source` و `site-www` هستند،
پس ویرایش‌ها و انتشارهای استودیو پس از راه‌اندازی دوباره می‌مانند؛ nginx
پوشهٔ `/usr/share/nginx/html/current` را ارائه می‌دهد که مقصد
**this_server** استودیو آن را یک‌جا جایگزین می‌کند. ولوم‌ها فقط هنگام
ساخته شدن از ایمیج پر می‌شوند: پس از آن ایمیج بازسازی‌شده جای فایل‌های
استودیو را نمی‌گیرد (برای شروع دوباره از مخزن، ولوم‌ها را حذف کنید). فایل
`compose.studio.yaml` حذف شده است؛ اگر آن را در `COMPOSE_FILE` گذاشته‌اید،
از آن‌جا بردارید.
