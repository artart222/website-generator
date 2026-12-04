# فهرست بررسی انتشار

[English](RELEASE_CHECKLIST.md)

گام‌های انتشار هفت بسته (`website-generator`، `wg-contracts`، `wg-themes`،
`wg-core`، `wg-commerce`، `wg-runtime` و `wg-studio`). این بسته‌ها همیشه یک
شمارهٔ نسخهٔ مشترک دارند.

## نسخه و تغییرنامه

- [ ] نسخه را انتخاب کنید: برای هر فاز تمام‌شدهٔ نقشهٔ راه یک نسخهٔ minor
      (`0.x.0`) و فقط برای رفع اشکال یک نسخهٔ patch (`0.x.y`).
- [ ] همهٔ بسته‌ها را در یک commit با
      `python scripts/bump_version.py x.y.z` به آن نسخه ببرید. این اسکریپت
      `version` را در `pyproject.toml` ریشه و در `packages/*/pyproject.toml`،
      وابستگی‌های دقیق بین بسته‌ها (`wg-core==`، `wg-contracts==`، extraهای
      ریشه)، `wg_studio.__version__`، وابستگی‌های `website-generator==` در
      `.github/workflows/tests.yml`، مقدار پیش‌فرض
      `.github/workflows/testpypi-trial.yml` و نمونهٔ نصب README را بازنویسی
      می‌کند (`--check` اول فایل‌ها را فهرست می‌کند). اگر نسخه‌ها یکی نباشند
      `tests/test_ci_and_packaging.py` شکست می‌خورد.
- [ ] دستور `rg -n "0\.OLD\.0" --glob '!CHANGELOG*.md'` چیزی پیدا نکند
      (`OLD` را با نسخهٔ minor قبلی جایگزین کنید).
- [ ] مدخل‌های `[Unreleased]` در `CHANGELOG.md` و `CHANGELOG.fa.md` را زیر
      `## [x.y.z] - YYYY-MM-DD` ببرید (در هر دو فایل همان عنوان‌ها).

## بررسی‌ها

همهٔ این‌ها در CI (`tests.yml` و `pylint.yml`) اجرا می‌شوند؛ پیش از برچسب
زدن آن‌ها را روی سیستم خودتان هم اجرا کنید:

```bash
python scripts/install_editable.py
python -m pytest --cov --cov-report=term-missing:skip-covered --cov-report=xml
ruff check .
mypy
pylint --rcfile=.pylintrc --fail-under=8.0 --fail-on=E,F $(git ls-files '*.py')
python scripts/audit_dependencies.py
python scripts/compile_messages.py --check
python scripts/studio_messages.py --check
```

- [ ] آزمون‌ها روی Ubuntu و Windows با پایتون 3.12 و 3.14 قبول شوند و
      پوشش (coverage) از کف تعیین‌شده در `[tool.coverage.report]` کمتر نشود.
- [ ] محک ساخت ۱۰۰۰ نوشته (`tests/test_build_benchmark.py`) قبول شود.
- [ ] `docker compose config -q` بدون خطا باشد و `docker compose up -d --build`
      سایت، `/admin/` و `/studio/` را بالا بیاورد.

## مستندات

- [ ] هر فصل `docs/en` ترجمه‌اش را در `docs/fa` داشته باشد و هر سند مرجع
      (`CHANGELOG`، `CONTRIBUTING`، `ARCHITECTURE`، `docs/user`،
      `docs/developer`، `docs/api` و `docs/examples`) نسخهٔ `.fa.md` کنار
      خودش داشته باشد؛ `tests/test_docs_parity.py` هر دو را بررسی می‌کند.
- [ ] تنظیمات تازه در جدول‌های `docs/en/docker.md`، `docs/en/studio.md` یا
      `docs/en/configuration.md` و نسخهٔ فارسی آن‌ها آمده باشند.

## بسته‌ها

- [ ] کارهای `package-core` و `package-shop` در CI چرخ‌ها (wheel) را ساخته و
      نمایه‌های `core`، `studio` و `shop` را با `scripts/smoke_install.py`
      روی Ubuntu و Windows آزموده باشند.
- [ ] اختیاری: چرخ‌های artifact به نام `wheels` را دستی در TestPyPI
      بارگذاری کنید و سپس workflow با نام **TestPyPI trial install** را با
      نسخهٔ تازه اجرا کنید.

## انتشار (هنوز راه‌اندازی نشده)

هنوز چیزی در PyPI اصلی منتشر نمی‌شود و برچسب git یا GitHub Release هم
وجود ندارد. وقتی راه‌اندازی شد:

- [ ] commit انتشار را با `vX.Y.Z` برچسب بزنید و برچسب را push کنید.
- [ ] از بخش تغییرنامه یک GitHub Release بسازید.
- [ ] چرخ‌ها را در PyPI بارگذاری کنید.
