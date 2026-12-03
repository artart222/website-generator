# انتشار

[English](../en/deploy.md)

## مقصدها

`wg deploy [target]` سایت را می‌سازد و منتشر می‌کند. مقصدها در
`config.yaml` تعریف می‌شوند؛ رازها هرگز آنجا نیستند.

```yaml
deploy:
  default: pages
  targets:
    vps:
      adapter: same_server
      root: /var/www/example.com
      reload_command: [sudo, systemctl, reload, nginx]
    pages:
      adapter: github_pages
    cloudflare:
      adapter: cloudflare_pages
      project: my-site
      mode: wrangler
```

`wg deploy --list` مقصدها را نشان می‌دهد، `--dry-run` دستورها را بدون اجرا
چاپ می‌کند و `--json` نتیجه را برای اسکریپت‌ها چاپ می‌کند.

## سرور خودتان

`same_server` خروجی را از راه یک پوشهٔ موقت در ریشهٔ وب کپی می‌کند، جابه‌جا
می‌کند و `reload_command` را اجرا می‌کند تا بازدیدکننده هرگز سایت نیمه‌کپی‌شده
نبیند. با `keep_previous: true` نسخهٔ قبلی در `<root>.previous` می‌ماند.

## GitHub Pages

`github_pages` خروجی را به شاخهٔ `gh-pages` مخزن `origin` (یا `repository:`)
می‌فرستد، همراه با `.nojekyll` و `cname` اختیاری. برای سایت پروژه
`site.base_url` را `https://<you>.github.io/<repo>` بگذارید؛ اگر `base_path`
هم‌خوان نباشد، انتشار انجام نمی‌شود. برای push با HTTPS نام یک متغیر محیطی
را با `token_env: GITHUB_TOKEN` بدهید.

```bash
wg deploy pages --dry-run
wg deploy pages
```

## Cloudflare Pages

`mode: wrangler` دستور `wrangler pages deploy` را با `CLOUDFLARE_API_TOKEN`
(و `CLOUDFLARE_ACCOUNT_ID`) از محیط اجرا می‌کند. wrangler باید از قبل نصب
باشد؛ هیچ‌وقت در لحظه دانلود نمی‌شود. `mode: git` به‌جای آن خروجی را به مخزنی
که به Cloudflare Pages وصل است push می‌کند.

```bash
export CLOUDFLARE_API_TOKEN=...   # from your shell, never from config.yaml
wg deploy cloudflare
```

## پرداخت روی مبدأ جداگانه

Pages فقط فایل استاتیک سرو می‌کند. runtime را روی یک VPS اجرا کنید
([داکر کامپوز](docker.md) را ببینید)، `public_base_url` مربوط به runtime را
در `config.yaml` نشانی VPS بگذارید و مبدأ Pages را با `WG_SITE_ORIGIN` مجاز کنید.
