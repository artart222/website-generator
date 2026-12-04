from __future__ import annotations

import importlib.util
import os
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from wg_runtime.envconfig import database_from_url, env_secret

BASE_DIR = Path(__file__).resolve().parent
# Repository root (config.yaml, themes/, source/) when installed from packages/wg-runtime.
PROJECT_ROOT = BASE_DIR.parent.parent.parent

# Detect a test run so secure production defaults don't block the test runner.
_UNDER_TEST = "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ


def _env_flag(name: str, default: str = "False") -> bool:
    return os.environ.get(name, default).lower() in {"1", "true", "yes"}


def _env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# Secure by default: production must opt OUT via explicit env vars. Under tests
# we default to DEBUG so a dev key/host config is used without external setup.
DEBUG = _env_flag("DJANGO_DEBUG", "True" if _UNDER_TEST else "False")

# Secrets can also come from files (DJANGO_SECRET_KEY_FILE, ...), which is how
# the Docker Compose stack passes its generated secrets.
SECRET_KEY = env_secret("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-insecure-key-not-for-production"
    else:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is not enabled."
        )

if DEBUG:
    ALLOWED_HOSTS = ["*"]
else:
    ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

# Where the runtime reads its integrations provider map from (no SSG import).
WG_CONFIG_PATH = os.environ.get("WG_CONFIG_PATH", str(PROJECT_ROOT / "config.yaml"))

# CORS: explicit allow-list (only used when DEBUG is False; DEBUG allows all).
WG_CORS_ALLOWED_ORIGINS = _env_list("WG_CORS_ALLOWED_ORIGINS")
# Packages that register runtime adapters (``module:callable`` returning an
# object with ``register_runtime_adapters(registry)``). A new payment gateway
# is a class implementing wg_contracts.integrations.PaymentProviderAdapter in
# its own package, added here; no core change is needed.
WG_RUNTIME_ADAPTER_PROVIDERS = _env_list(
    "WG_RUNTIME_ADAPTER_PROVIDERS", "wg_commerce.extension:get_extension"
)

# Hosts that checkout success/failure/status URLs may redirect to (prevents
# open redirects). Defaults to the CORS origins' hosts, plus localhost in DEBUG.
# A leading dot (".example.com") also allows subdomains.
WG_ALLOWED_REDIRECT_HOSTS = _env_list("WG_ALLOWED_REDIRECT_HOSTS")
if not WG_ALLOWED_REDIRECT_HOSTS:
    WG_ALLOWED_REDIRECT_HOSTS = [
        host
        for host in (urlsplit(origin).hostname for origin in WG_CORS_ALLOWED_ORIGINS)
        if host
    ]
    if DEBUG:
        WG_ALLOWED_REDIRECT_HOSTS += ["localhost", "127.0.0.1"]

# Payment callback signing: ON by default. A callback can only change an
# order's state with a valid HMAC-SHA256 signature (or when the payment adapter
# verifies server-to-server with the provider). Signing may only be disabled
# in DEBUG, and production refuses to start without a strong secret.
WG_REQUIRE_SIGNED_CALLBACKS = _env_flag("WG_REQUIRE_SIGNED_CALLBACKS", "True")
WG_PAYMENT_CALLBACK_SECRET = env_secret("WG_PAYMENT_CALLBACK_SECRET")
WG_MIN_CALLBACK_SECRET_LENGTH = 32
# Mock payment adapters (e.g. the shaparak_like demo gateway) are allowed in
# DEBUG and refused otherwise, unless explicitly enabled for a public demo.
WG_ALLOW_MOCK_PAYMENTS = _env_flag("WG_ALLOW_MOCK_PAYMENTS", "True" if DEBUG else "False")
if not DEBUG:
    if not WG_REQUIRE_SIGNED_CALLBACKS:
        raise ImproperlyConfigured(
            "WG_REQUIRE_SIGNED_CALLBACKS cannot be disabled when DJANGO_DEBUG is off."
        )
    if len(WG_PAYMENT_CALLBACK_SECRET) < WG_MIN_CALLBACK_SECRET_LENGTH:
        raise ImproperlyConfigured(
            "WG_PAYMENT_CALLBACK_SECRET must be set (at least "
            f"{WG_MIN_CALLBACK_SECRET_LENGTH} characters) when DJANGO_DEBUG is off."
        )

# Checkout limits. Prices always come from the catalog (ProductVariant); the
# storefront only sends SKU + quantity, and quantity must be within 1..N.
WG_CHECKOUT_MAX_QUANTITY = int(os.environ.get("WG_CHECKOUT_MAX_QUANTITY", "100"))
WG_CHECKOUT_MAX_LINES = int(os.environ.get("WG_CHECKOUT_MAX_LINES", "50"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "wg_runtime.runtime",
]

# The studio panel (wg-studio), when installed, is served by the runtime at
# /studio/ and manages its products and orders too.
WG_STUDIO_ENABLED = _env_flag("WG_STUDIO_ENABLED", "True") and importlib.util.find_spec("wg_studio") is not None
if WG_STUDIO_ENABLED:
    INSTALLED_APPS.append("wg_studio")

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Several sites (WG_SITES_FILE): picks the site by host or path prefix.
    "wg_contracts.django_sites.SiteMiddleware",
    "wg_runtime.middleware.CORSMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "wg_runtime.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

WSGI_APPLICATION = "wg_runtime.wsgi.application"
ASGI_APPLICATION = "wg_runtime.asgi.application"

DATABASE_ENGINE = os.environ.get("RUNTIME_DATABASE_ENGINE", "sqlite").lower()
DATABASE_NAME = os.environ.get("RUNTIME_DATABASE_NAME", str(BASE_DIR / "db.sqlite3"))
DATABASE_USER = os.environ.get("RUNTIME_DATABASE_USER", "")
DATABASE_PASSWORD = env_secret("RUNTIME_DATABASE_PASSWORD")
DATABASE_HOST = os.environ.get("RUNTIME_DATABASE_HOST", "")
DATABASE_PORT = os.environ.get("RUNTIME_DATABASE_PORT", "")

# RUNTIME_DATABASE_URL (postgres://user@host:5432/name or
# sqlite:////path/db.sqlite3) wins over the individual RUNTIME_DATABASE_* vars.
DATABASE_URL = os.environ.get("RUNTIME_DATABASE_URL", "")
if DATABASE_URL:
    try:
        DATABASES = {
            "default": database_from_url(
                DATABASE_URL, password=DATABASE_PASSWORD, base_dir=BASE_DIR
            )
        }
    except ValueError as exc:
        raise ImproperlyConfigured(f"RUNTIME_DATABASE_URL: {exc}") from exc
elif DATABASE_ENGINE in {"postgresql", "postgres"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": DATABASE_NAME,
            "USER": DATABASE_USER,
            "PASSWORD": DATABASE_PASSWORD,
            "HOST": DATABASE_HOST,
            "PORT": DATABASE_PORT,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": DATABASE_NAME,
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Cache backs DRF throttling. Use a shared Redis cache when running more than
# one worker process (RUNTIME_CACHE_URL=redis://host:6379/1); otherwise each
# process keeps its own counters.
RUNTIME_CACHE_URL = os.environ.get("RUNTIME_CACHE_URL", "")
if RUNTIME_CACHE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": RUNTIME_CACHE_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "wg-runtime",
        }
    }

# Translation groundwork: Persian and English. Messages live in
# wg_runtime/locale/<lang>/LC_MESSAGES/django.po; compile them with
# `python scripts/compile_messages.py` (no GNU gettext needed).
LANGUAGE_CODE = os.environ.get("RUNTIME_LANGUAGE_CODE", "en-us")
LANGUAGES = [
    ("fa", "فارسی"),
    ("en", "English"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_L10N = True
USE_TZ = True

STATIC_URL = "/static/"
# collectstatic target (the admin's CSS/JS), served by nginx in Docker.
if os.environ.get("RUNTIME_STATIC_ROOT"):
    STATIC_ROOT = os.environ["RUNTIME_STATIC_ROOT"]
MEDIA_URL = os.environ.get("RUNTIME_MEDIA_URL", "/media/")
MEDIA_ROOT = os.environ.get("RUNTIME_MEDIA_ROOT", str(BASE_DIR / "media"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
# Keep database connections open between requests (seconds; 0 = per request).
DATABASES["default"]["CONN_MAX_AGE"] = int(os.environ.get("RUNTIME_DATABASE_CONN_MAX_AGE", "0"))

_RENDERERS = ["rest_framework.renderers.JSONRenderer"]
if DEBUG:
    _RENDERERS.append("rest_framework.renderers.BrowsableAPIRenderer")

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": _RENDERERS,
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # Per-endpoint rate limits (views set ``throttle_scope``). Override with
    # e.g. WG_THROTTLE_LOGIN=5/min. Requests over the limit get HTTP 429.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": os.environ.get("WG_THROTTLE_LOGIN", "10/min"),
        "checkout": os.environ.get("WG_THROTTLE_CHECKOUT", "30/min"),
        "payment_callback": os.environ.get("WG_THROTTLE_PAYMENT_CALLBACK", "120/min"),
        "order_status": os.environ.get("WG_THROTTLE_ORDER_STATUS", "120/min"),
    },
    # Number of trusted reverse proxies in front of the runtime, so throttling
    # keys on the real client IP from X-Forwarded-For (None = use REMOTE_ADDR).
    "NUM_PROXIES": int(os.environ["WG_NUM_PROXIES"]) if os.environ.get("WG_NUM_PROXIES") else None,
}

# JWT: staff obtain tokens via POST /token/obtain/ (username + password).
# Storefront endpoints explicitly use AllowAny; admin routes require staff JWT.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5 if _UNDER_TEST else 60),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=1 if _UNDER_TEST else 24),
    "ROTATE_REFRESH_TOKENS": False,
    "SIGNING_KEY": SECRET_KEY,
}

# Order e-mails (item 4.11): off by default. Placed / paid / shipped, to the
# customer (``customer_email`` given at checkout) and the seller. SMTP comes
# from the environment only; the password also from WG_SMTP_PASSWORD_FILE.
# Sent through the outbox and Celery; WG_EMAIL_SYNC=True (or a broker that
# cannot be reached) sends right after the order is saved instead.
WG_EMAIL_NOTIFICATIONS = _env_flag("WG_EMAIL_NOTIFICATIONS", "False")
WG_EMAIL_SYNC = _env_flag("WG_EMAIL_SYNC", "False")
WG_EMAIL_SELLER = _env_list("WG_EMAIL_SELLER")
WG_EMAIL_LANGUAGE = os.environ.get("WG_EMAIL_LANGUAGE", "").strip()
WG_EMAIL_SHOP_NAME = os.environ.get("WG_EMAIL_SHOP_NAME", "").strip()
# Django 6.1 MAILERS (the EMAIL_* settings are deprecated). The operator
# still sets the same WG_* / SMTP environment variables (and *_FILE secrets).
def build_mailers(environ: dict[str, str] | None = None) -> dict[str, dict[str, object]]:
    """``MAILERS`` from ``WG_SMTP_*`` / ``WG_EMAIL_BACKEND`` (and password files)."""
    env = os.environ if environ is None else environ
    use_ssl = (env.get("WG_SMTP_SSL") or "False").lower() in {"1", "true", "yes"}
    use_tls = (env.get("WG_SMTP_STARTTLS") or "True").lower() in {"1", "true", "yes"} and not use_ssl
    return {
        "default": {
            "BACKEND": env.get("WG_EMAIL_BACKEND") or "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env.get("WG_SMTP_HOST") or "localhost",
                "port": int(env.get("WG_SMTP_PORT") or "587"),
                "username": env.get("WG_SMTP_USER", ""),
                "password": env_secret("WG_SMTP_PASSWORD", env),
                "use_ssl": use_ssl,
                "use_tls": use_tls,
                "timeout": int(env.get("WG_SMTP_TIMEOUT") or "15"),
            },
        }
    }


MAILERS = build_mailers()
DEFAULT_FROM_EMAIL = os.environ.get("WG_EMAIL_FROM", "").strip() or "shop@localhost"

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_TASK_ALWAYS_EAGER = _env_flag(
    "CELERY_TASK_ALWAYS_EAGER", "True" if _UNDER_TEST else "False"
)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "retry-due-outbox-events": {
        "task": "wg_runtime.runtime.integrations.tasks.retry_due_outbox_events",
        "schedule": 60.0,
        "args": (100,),
    }
}

# Transport security. Applied automatically whenever DEBUG is off; each switch
# can be overridden through the environment (e.g. an Iranian VPS that
# terminates TLS on a reverse proxy sets DJANGO_SECURE_PROXY_SSL_HEADER=True).
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
if not DEBUG:
    SECURE_SSL_REDIRECT = _env_flag("DJANGO_SECURE_SSL_REDIRECT", "True")
    SESSION_COOKIE_SECURE = _env_flag("DJANGO_SESSION_COOKIE_SECURE", "True")
    CSRF_COOKIE_SECURE = _env_flag("DJANGO_CSRF_COOKIE_SECURE", "True")
    SESSION_COOKIE_HTTPONLY = True
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_flag("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", "False")
    SECURE_HSTS_PRELOAD = _env_flag("DJANGO_SECURE_HSTS_PRELOAD", "False")
    if _env_flag("DJANGO_SECURE_PROXY_SSL_HEADER", "False"):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
