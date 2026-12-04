"""Settings for a standalone studio (no wg-runtime installed).

When ``wg-runtime`` is installed the runtime settings include the studio
(``/studio/`` next to the API and admin) and this module is not used.
Secrets only come from the environment (``DJANGO_SECRET_KEY`` or
``DJANGO_SECRET_KEY_FILE``); nothing here is a production secret.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from wg_contracts.envconfig import database_from_url, env_secret

from .site import site_root, studio_data_dir

_UNDER_TEST = "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ


def _env_flag(name: str, default: str = "False") -> bool:
    return os.environ.get(name, default).lower() in {"1", "true", "yes"}


def _env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = _env_flag("DJANGO_DEBUG", "False")
SECRET_KEY = env_secret("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or _UNDER_TEST:
        SECRET_KEY = "dev-insecure-studio-key-not-for-production"
    else:
        raise ImproperlyConfigured(
            "Set DJANGO_SECRET_KEY (or DJANGO_SECRET_KEY_FILE) for the studio, "
            "or DJANGO_DEBUG=True on your own computer."
        )

ALLOWED_HOSTS = ["*"] if DEBUG else _env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# The site the studio edits, builds and publishes (config.yaml lives here).
WG_CONFIG_PATH = os.environ.get("WG_CONFIG_PATH", str(site_root() / "config.yaml"))

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "wg_studio",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Several sites (WG_SITES_FILE): picks the site by host or path prefix.
    "wg_contracts.django_sites.SiteMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "wg_studio.root_urls"
WSGI_APPLICATION = "wg_studio.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    }
]

_DATABASE_URL = os.environ.get("WG_STUDIO_DATABASE_URL", "")
_DATABASE_PASSWORD = env_secret("WG_STUDIO_DATABASE_PASSWORD")
if _DATABASE_URL:
    try:
        DATABASES = {"default": database_from_url(_DATABASE_URL, password=_DATABASE_PASSWORD)}
    except ValueError as exc:
        raise ImproperlyConfigured(f"WG_STUDIO_DATABASE_URL: {exc}") from exc
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(studio_data_dir() / "studio.sqlite3"),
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

LOGIN_URL = "wg_studio:login"
LANGUAGE_CODE = "fa"
LANGUAGES = [("fa", "فارسی"), ("en", "English")]
USE_I18N = True
USE_TZ = True
TIME_ZONE = os.environ.get("WG_STUDIO_TIME_ZONE", "Asia/Tehran")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
if not DEBUG and not _UNDER_TEST:
    SESSION_COOKIE_SECURE = _env_flag("DJANGO_SESSION_COOKIE_SECURE", "True")
    CSRF_COOKIE_SECURE = _env_flag("DJANGO_CSRF_COOKIE_SECURE", "True")
    if _env_flag("DJANGO_SECURE_PROXY_SSL_HEADER", "False"):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

BASE_DIR = Path(__file__).resolve().parent
