"""Django settings for Septicdue.

Every deployment-specific value comes from an environment variable so a county
can run the published container image without editing code. See
``.env.example`` for the full list.
"""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent
PACKAGE_DIR = Path(__file__).resolve().parent


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value not in (None, "") else default


def env_list(name: str, default: str = "") -> list[str]:
    value = os.environ.get(name, default)
    return [item.strip() for item in value.split(",") if item.strip()]


# --- Core ---------------------------------------------------------------

DEBUG = env_bool("SEPTICDUE_DEBUG", False)

SECRET_KEY = env("SEPTICDUE_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-development-only-key-change-me"
    else:
        raise ImproperlyConfigured(
            "Set SEPTICDUE_SECRET_KEY (or SEPTICDUE_DEBUG=1 for development)."
        )

ALLOWED_HOSTS = env_list("SEPTICDUE_ALLOWED_HOSTS", "localhost")
# The container health check calls /healthz on the loopback address.
ALLOWED_HOSTS += [h for h in ("localhost", "127.0.0.1", "[::1]") if h not in ALLOWED_HOSTS]
CSRF_TRUSTED_ORIGINS = env_list("SEPTICDUE_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.humanize",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "septicdue.core",
    "septicdue.accounts",
    "septicdue.registry",
    "septicdue.service",
    "septicdue.compliance",
    "septicdue.notify",
    "septicdue.imports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "septicdue.core.middleware.PermissionsPolicyMiddleware",
]

ROOT_URLCONF = "septicdue.urls"
WSGI_APPLICATION = "septicdue.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [PACKAGE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "septicdue.core.context_processors.septicdue",
            ],
        },
    },
]

# --- Database -----------------------------------------------------------

DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=env_int("SEPTICDUE_DB_CONN_MAX_AGE", 60),
        conn_health_checks=True,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Auth ---------------------------------------------------------------

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalization ----------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("SEPTICDUE_TIME_ZONE", "America/New_York")
USE_I18N = True
USE_TZ = True

# --- Static and media files ---------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = Path(env("SEPTICDUE_STATIC_ROOT", str(BASE_DIR / "staticfiles")))
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("SEPTICDUE_MEDIA_ROOT", str(BASE_DIR / "media")))

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# Phone photos are downscaled in the browser, but keep a hard ceiling.
DATA_UPLOAD_MAX_MEMORY_SIZE = env_int("SEPTICDUE_MAX_REQUEST_BYTES", 40 * 1024 * 1024)
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
SEPTICDUE_MAX_PHOTOS_PER_VISIT = env_int("SEPTICDUE_MAX_PHOTOS_PER_VISIT", 12)
SEPTICDUE_PHOTO_MAX_PIXELS = env_int("SEPTICDUE_PHOTO_MAX_PIXELS", 2048)

# --- Security -----------------------------------------------------------

HTTPS = env_bool("SEPTICDUE_HTTPS", not DEBUG)
SECURE_SSL_REDIRECT = HTTPS and env_bool("SEPTICDUE_SSL_REDIRECT", True)
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
SECURE_HSTS_SECONDS = env_int("SEPTICDUE_HSTS_SECONDS", 31536000 if HTTPS else 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SEPTICDUE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("SEPTICDUE_HSTS_PRELOAD", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
CSRF_FAILURE_VIEW = "septicdue.core.views.csrf_failure"
SESSION_COOKIE_AGE = env_int("SEPTICDUE_SESSION_SECONDS", 60 * 60 * 24 * 14)
if env_bool("SEPTICDUE_BEHIND_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
# Strict Content Security Policy: no inline scripts or styles anywhere.
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:", "blob:"],
    "connect-src": [CSP.SELF],
    "font-src": [CSP.SELF],
    "manifest-src": [CSP.SELF],
    "worker-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}
SILENCED_SYSTEM_CHECKS = env_list("SEPTICDUE_SILENCED_SYSTEM_CHECKS")

# --- Email ------------------------------------------------------------

_EMAIL_BACKEND = env(
    "SEPTICDUE_EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
_EMAIL_OPTIONS = {}
if _EMAIL_BACKEND.endswith("smtp.EmailBackend"):
    _EMAIL_OPTIONS = {
        "host": env("SEPTICDUE_EMAIL_HOST", "localhost"),
        "port": env_int("SEPTICDUE_EMAIL_PORT", 587),
        "username": env("SEPTICDUE_EMAIL_HOST_USER", ""),
        "password": env("SEPTICDUE_EMAIL_HOST_PASSWORD", ""),
        "use_tls": env_bool("SEPTICDUE_EMAIL_USE_TLS", True),
        "timeout": env_int("SEPTICDUE_EMAIL_TIMEOUT", 20),
    }
MAILERS = {"default": {"BACKEND": _EMAIL_BACKEND, "OPTIONS": _EMAIL_OPTIONS}}
DEFAULT_FROM_EMAIL = env("SEPTICDUE_DEFAULT_FROM_EMAIL", "septic@localhost")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# --- Septicdue ----------------------------------------------------------

# Absolute base URL used in letters, QR codes and text messages.
SEPTICDUE_PUBLIC_URL = env("SEPTICDUE_PUBLIC_URL", "http://localhost:8000").rstrip("/")

# Schedule stages: due within this many days counts as "due soon".
SEPTICDUE_DUE_SOON_DAYS = env_int("SEPTICDUE_DUE_SOON_DAYS", 30)
# Overdue by more than this many days is escalated to a final notice.
SEPTICDUE_ESCALATE_AFTER_DAYS = env_int("SEPTICDUE_ESCALATE_AFTER_DAYS", 60)
# Do not write another letter of the same stage for a system within this window.
SEPTICDUE_LETTER_COOLDOWN_DAYS = env_int("SEPTICDUE_LETTER_COOLDOWN_DAYS", 30)
# Homeowner reminders go out this many days before a due date.
SEPTICDUE_REMINDER_DAYS = [
    int(d) for d in env_list("SEPTICDUE_REMINDER_DAYS", "30,7") if d.lstrip("-").isdigit()
]

# Pluggable SMS gateway: console, locmem, twilio, webhook or disabled.
SEPTICDUE_SMS_BACKEND = env("SEPTICDUE_SMS_BACKEND", "septicdue.notify.sms.ConsoleBackend")
SEPTICDUE_SMS_FROM = env("SEPTICDUE_SMS_FROM", "")
SEPTICDUE_SMS_INBOUND_SECRET = env("SEPTICDUE_SMS_INBOUND_SECRET", "")
SEPTICDUE_SMS_WEBHOOK_URL = env("SEPTICDUE_SMS_WEBHOOK_URL", "")
SEPTICDUE_SMS_WEBHOOK_TOKEN = env("SEPTICDUE_SMS_WEBHOOK_TOKEN", "")
SEPTICDUE_TWILIO_ACCOUNT_SID = env("SEPTICDUE_TWILIO_ACCOUNT_SID", "")
SEPTICDUE_TWILIO_AUTH_TOKEN = env("SEPTICDUE_TWILIO_AUTH_TOKEN", "")
SEPTICDUE_SMS_TIMEOUT = env_int("SEPTICDUE_SMS_TIMEOUT", 10)

# --- Logging ------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": env("SEPTICDUE_LOG_LEVEL", "INFO")},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}
