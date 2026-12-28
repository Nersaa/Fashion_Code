"""
Project settings. Everything that differs between a laptop and a server comes from backend/.env
(see backend/.env.example). BASE_DIR is backend/, the Django half of the repository.
"""
import socket
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
# --- Brand and external links -----------------------------------------------
SITE_NAME = env("SITE_NAME", default="FASHION CODE")
SITE_SLOGAN = env("SITE_SLOGAN", default="")  # empty: the translated one from apps/core/brand.py
# The stylist's name, photos, "About me" and social links are edited in the admin (Pages > Stylist profile).
# Address of the public site (the Next.js app): links in emails and the payment page's
# "back to the shop" link lead there.
SITE_URL = env("SITE_URL", default="http://localhost:3000").rstrip("/")

# The browser reaches Django through the Next.js server (same origin), so form posts carry
# the site's Origin. It has to be trusted for CSRF checks, in the admin as well.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[]) or [SITE_URL]


def home_address():
    """This computer's address in the home network, e.g. 192.168.1.3; None without a network."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))  # only picks the network card, nothing is sent
        except OSError:
            return None
        return probe.getsockname()[0]


if DEBUG and "//localhost:" in SITE_URL:
    # Locally the site also opens as 127.0.0.1 and, from a phone on the same Wi-Fi, by this computer's address
    CSRF_TRUSTED_ORIGINS += [
        SITE_URL.replace("//localhost:", f"//{address}:") for address in ("127.0.0.1", home_address()) if address
    ]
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
# The owner's own Telegram ID (press Start in the bot once): server errors, admin sign-ins, backups
TELEGRAM_ALERTS_CHAT_ID = env("TELEGRAM_ALERTS_CHAT_ID", default="")

INSTALLED_APPS = [
    "apps.core.admin_config.StudioAdminConfig",  # the admin with two-step sign-in
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "apps.core",
    "apps.accounts",
    "apps.lookbooks",
    "apps.quiz",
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
    "django_otp.middleware.OTPMiddleware",  # request.user.is_verified(): the admin's second step was passed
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
# The usual sign-in, plus a limit on wrong passwords per email and per address (apps.core.ratelimit)
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.LimitedModelBackend"]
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
# Rate limits keep their counters here. Locally the memory of one process is enough; on a server
# use a cache all workers share: dbcache://django_cache (then `manage.py createcachetable`) or redis://…
# (an empty CACHE_URL= line means the default too).
CACHES = {"default": env.cache_url_config(env("CACHE_URL", default="") or "locmemcache://")}
# The header nginx puts the visitor's address into (X-Real-IP). Empty: the address is unknown and
# only the per-account limits apply. Never set it without a proxy that overwrites the header.
CLIENT_IP_HEADER = env("CLIENT_IP_HEADER", default="")

# The admin: its address and the second sign-in step (a code from an authenticator app,
# apps/core/admin_site.py). On a server pick an address that is hard to guess, e.g. "studio-k7f3q",
# and give the Next.js site the same ADMIN_PATH (it passes that path on to Django).
ADMIN_PATH = env("ADMIN_PATH", default="admin").strip("/") or "admin"
ADMIN_2FA = env.bool("ADMIN_2FA", default=True)
OTP_TOTP_ISSUER = SITE_NAME  # the name the authenticator app shows

INSECURE_KEYS = {"", "dev-insecure-change-me", "change-me", "build"}
if not DEBUG and (SECRET_KEY in INSECURE_KEYS or len(SECRET_KEY) < 40):
    # Sessions, password reset links and Telegram codes are signed with it
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured(
        "SECRET_KEY must be a long random value on a server (50+ characters). Generate one with: "
        "python -c \"from django.core.management.utils import get_random_secret_key as k; print(k())\""
    )

X_FRAME_OPTIONS = "DENY"  # no page of Django's (the admin included) may be shown in someone else's frame
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = env.bool("SECURE_COOKIES", default=True)
    CSRF_COOKIE_SECURE = env.bool("SECURE_COOKIES", default=True)
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # Browsers remember to use HTTPS only (the site sends the same header for its pages)
    SECURE_HSTS_SECONDS = env.int("HSTS_SECONDS", default=60 * 60 * 24 * 365)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
        # Errors to the owner in Telegram (TELEGRAM_ALERTS_CHAT_ID)
        "owner": {"class": "apps.core.alerts.OwnerAlertHandler", "level": "ERROR"},
    },
    "loggers": {
        "apps": {"handlers": ["console", "owner"], "level": "INFO"},
        "django.request": {"handlers": ["owner"], "level": "ERROR"},
    },
}
