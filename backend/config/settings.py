"""
Project settings. Everything that differs between a laptop and a server comes from backend/.env
(see backend/.env.example). BASE_DIR is backend/, the Django half of the repository.
"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
# --- Brand and external links -----------------------------------------------
SITE_NAME = env("SITE_NAME", default="Style & Identity Lab")
SITE_SLOGAN = env("SITE_SLOGAN", default="Discover your identity through fashion.")
# The stylist's name, photos, "About me" and social links are edited in the admin (Pages > Stylist profile).
# Address of the public site (the Next.js app): links in emails and the payment page's
# "back to the shop" link lead there.
SITE_URL = env("SITE_URL", default="http://localhost:3000").rstrip("/")

# The browser reaches Django through the Next.js server (same origin), so form posts carry
# the site's Origin. It has to be trusted for CSRF checks, in the admin as well.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[]) or [SITE_URL]
if DEBUG and "//localhost:" in SITE_URL:
    # Locally the site also opens as 127.0.0.1
    CSRF_TRUSTED_ORIGINS.append(SITE_URL.replace("//localhost:", "//127.0.0.1:"))
BOOKING_URL = env("BOOKING_URL", default="")  # Cal.com / Calendly link for consultations

# Publish the editor's lookbooks without moderation (by default the owner approves them)
EDITOR_AUTOPUBLISH = env.bool("EDITOR_AUTOPUBLISH", default=False)

# --- plata by mono ---------------------------------------------------------------
# The token from the business cabinet (web.monobank.ua > plata by mono > API), or a test token from
# api.monobank.ua (any card number that passes the Luhn check, no money moves).
MONOBANK_TOKEN = env("MONOBANK_TOKEN", default="")
# Where mono posts payment changes. Must be reachable from the internet; by default SITE_URL + /billing/mono/.
MONOBANK_WEBHOOK_URL = env("MONOBANK_WEBHOOK_URL", default="")

# --- Telegram -----------------------------------------------------------------
# The bot lets subscribers into the closed channel and removes them when access ends.
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", default="")
TELEGRAM_BOT_USERNAME = env("TELEGRAM_BOT_USERNAME", default="")  # optional: asked from Telegram otherwise
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID", default="")  # e.g. -1001234567890; `manage.py telegram_bot --check`
TELEGRAM_WEBHOOK_SECRET = env("TELEGRAM_WEBHOOK_SECRET", default="")  # only on the server, with --set-webhook
# With DEBUG, `manage.py runserver` also runs the bot (long polling); False to run `manage.py telegram_bot` yourself
TELEGRAM_POLL_WITH_RUNSERVER = env.bool("TELEGRAM_POLL_WITH_RUNSERVER", default=True)
# Where the bot reports paid services: the stylist's chat with the bot or a private group (/chatid tells the ID)
TELEGRAM_ORDERS_CHAT_ID = env("TELEGRAM_ORDERS_CHAT_ID", default="")
TELEGRAM_ORDERS_LANGUAGE = env("TELEGRAM_ORDERS_LANGUAGE", default="ru")  # language of those reports
# The stylist's @username: buyers without a Telegram username are asked to write first
TELEGRAM_STYLIST_USERNAME = env("TELEGRAM_STYLIST_USERNAME", default="")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.core",
    "apps.accounts",
    "apps.lookbooks",
    "apps.billing",
    "apps.pages",
    "apps.telegram",
    "apps.api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "apps.core.middleware.AdminLanguageMiddleware",
    "apps.core.middleware.ApiLanguageMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    # Empty DATABASE_URL = SQLite file backend/db.sqlite3 (fine for development)
    "default": env.db_url_config(env("DATABASE_URL", default="") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "apps.accounts.validators.NotCurrentPasswordValidator"},
]

# --- API for the Next.js site ---------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.api.auth.CsrfSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
}

# --- Languages ----------------------------------------------------------------
# Site URLs carry the language (/en/, /ru/, /uk/); the API answers in the language of the
# X-Language header. The admin is always English.
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", "English"),
    ("ru", "Русский"),
    ("uk", "Українська"),
]
ADMIN_LANGUAGE_CODE = "en"
# If a lookbook has no text in the visitor's language, show the first filled one from this list
CONTENT_FALLBACK_LANGUAGES = ["en", "ru", "uk"]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Warsaw"
USE_I18N = True
USE_TZ = True

# --- Static and uploaded files ------------------------------------------------
STATIC_URL = "/static/"  # the admin's own files; the site's design lives in frontend/
STATIC_ROOT = BASE_DIR / "staticfiles"

# Public files: look covers, profile photos, screenshots (they are the shop window)
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Private files: photos of pieces inside paid lookbooks. Served only by a view that
# checks access. On the server nginx sends them itself via X-Accel-Redirect.
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"
PRIVATE_MEDIA_URL = "/private-media/"
PRIVATE_MEDIA_X_ACCEL = env.bool("PRIVATE_MEDIA_X_ACCEL", default=False)

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": PRIVATE_MEDIA_URL},
    },
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024

# --- Email --------------------------------------------------------------------
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)  # port 587
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)  # port 465 instead (then EMAIL_USE_TLS=False)
EMAIL_TIMEOUT = 15  # seconds: a stuck mail server must not hang the request
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@localhost")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
ADMINS = env.list("ADMIN_EMAILS", default=[])

# --- Server security ----------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = env.bool("SECURE_COOKIES", default=True)
    CSRF_COOKIE_SECURE = env.bool("SECURE_COOKIES", default=True)
    SECURE_CONTENT_TYPE_NOSNIFF = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "INFO"},
    },
}
