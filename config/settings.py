import os
from pathlib import Path

import dj_database_url

from . import deployment

BASE_DIR = Path(__file__).resolve().parent.parent
ENVIRONMENT = os.getenv("RUMBO_ENV", "development")
_credential = deployment.source(ENVIRONMENT)
SECRET_KEY = _credential("SECRET_KEY")
if not SECRET_KEY:
    raise ValueError("Set SECRET_KEY in the application credentials.")
DEBUG = os.getenv("DEBUG") == "1"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
CSRF_TRUSTED_ORIGINS = list(filter(None, os.getenv("TRUSTED_ORIGINS", "").split(",")))
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("HTTPS") == "1"
SESSION_COOKIE_AGE = 86400 * 14
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "study",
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
]
ROOT_URLCONF = "config.urls"
DIST = BASE_DIR / "frontend/dist"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [DIST],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = {
    "default": dj_database_url.parse(
        _credential("DATABASE_URL") or f"sqlite:///{BASE_DIR}/rumbo.sqlite3",
        conn_max_age=60,
        conn_health_checks=True,
    )
}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name + "Validator"}
    for name in [
        "UserAttributeSimilarity",
        "MinimumLength",
        "CommonPassword",
        "NumericPassword",
    ]
]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = os.getenv("TIME_ZONE", "Europe/Berlin")
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [DIST] if DIST.is_dir() else []
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_RATES": {"anon": "20/min", "user": "120/min"},
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
}
AI_URL = os.getenv("AI_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("AI_MODEL", "")
AI_KEY = _credential("AI_KEY", "")
TRANSCRIBE_MODEL = os.getenv("TRANSCRIBE_MODEL", "")
NEWS_FEEDS = os.getenv("NEWS_FEEDS", "").split()
SPEECH_MODEL = os.getenv("SPEECH_MODEL", "")
SPEECH_VOICE = os.getenv("SPEECH_VOICE", "alloy")

# Only the server reads credentials. The database only names providers.
OPENAI_API_KEY = _credential("OPENAI_API_KEY", "")
MISTRAL_API_KEY = _credential("MISTRAL_API_KEY", "")
OLLAMA_URL = os.getenv("OLLAMA_URL", "").rstrip("/")
AI_EXTRA_PROVIDERS = _credential("AI_EXTRA_PROVIDERS", "")

CONSENT_VERSION = 1
DATA_KEYS = list(filter(None, _credential("DATA_KEYS", "").split(",")))
SITE_URL = os.getenv("SITE_URL", "http://localhost:8000").rstrip("/")
FEATURES = deployment.flags(os.getenv("FEATURES"))
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = _credential("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("FROM_EMAIL", "studio@localhost")
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 1
FILE_UPLOAD_MAX_MEMORY_SIZE = 9 * 1024 * 1024
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "same-origin"
SECRET_KEY_FALLBACKS = list(filter(None, _credential("OLD_SECRET_KEYS", "").split(",")))
if ENVIRONMENT not in ("development", "staging", "production"):
    raise ValueError("Invalid environment")
if ENVIRONMENT != "development":
    if (
        DEBUG
        or not SESSION_COOKIE_SECURE
        or not DATA_KEYS
        or not SITE_URL.startswith("https://")
        or len(SECRET_KEY) < 50
        or "*" in ALLOWED_HOSTS
    ):
        raise ValueError(
            "Set independent keys, HTTPS, site URL and explicit hosts for deployment"
        )
    from cryptography.fernet import Fernet

    for data_key in DATA_KEYS:
        Fernet(data_key)
    if (
        DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql"
        or DATABASES["default"].get("OPTIONS", {}).get("sslmode") != "verify-full"
    ):
        raise ValueError(
            "Configure a dedicated PostgreSQL database with sslmode=verify-full"
        )
    if AI_KEY and not AI_URL.startswith("https://"):
        raise ValueError("Use HTTPS for credentialed AI endpoints.")
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.getenv("HSTS_SUBDOMAINS") == "1"
    SECURE_HSTS_PRELOAD = (
        SECURE_HSTS_INCLUDE_SUBDOMAINS and os.getenv("HSTS_PRELOAD") == "1"
    )
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^health/live$"]
    SECURE_HSTS_SECONDS = 31536000
MIDDLEWARE.insert(1, "study.platform.Guard")
AUTHENTICATION_BACKENDS = ["study.accounts.Authentication"]
FREE_CALLS = int(os.getenv("FREE_CALLS", "80"))
PREMIUM_CALLS = int(os.getenv("PREMIUM_CALLS", "80"))
AUDIO_REGION = os.getenv("AUDIO_REGION", "")
AUDIO_KEY = _credential("AUDIO_KEY", "")
AUDIO_LOCALES = os.getenv("AUDIO_LOCALES", "").split()
AUDIO_RATE = os.getenv("AUDIO_RATE", "")
VIDEO_ORIGIN = os.getenv("VIDEO_ORIGIN", "")
CURRENCIES = os.getenv("CURRENCIES", "").lower().split()
STRIPE_KEY = _credential("STRIPE_KEY", "")
STRIPE_WEBHOOK_SECRET = _credential("STRIPE_WEBHOOK_SECRET", "")
PREMIUM_PRICE = os.getenv("PREMIUM_PRICE", "")
COMMISSION_BPS = os.getenv("COMMISSION_BPS", "")
MERCHANT = os.getenv("MERCHANT", "")
SPONSOR = os.getenv("SPONSOR", "")
ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")
NEWS_RIGHTS = os.getenv("NEWS_RIGHTS", "").split()
OPERATOR = os.getenv("OPERATOR", "")
CONTACT = os.getenv("CONTACT", "")
PROVIDER_NOTICE = os.getenv("PROVIDER_NOTICE", "")
TERMS = os.getenv("TERMS", "")

EMAIL_TIMEOUT = 12
SESSION_COOKIE_HTTPONLY = True
# Never include query strings, usernames, uploaded files or provider replies in HTTP access logs.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"safe": {"format": "{levelname} {name}", "style": "{"}},
    "handlers": {"redacted": {"class": "logging.StreamHandler", "formatter": "safe"}},
    "loggers": {
        key: {"handlers": ["redacted"], "level": "WARNING", "propagate": False}
        for key in [
            "django.request",
            "django.security",
            "django.server",
            "httpx",
            "httpcore",
        ]
    },
}

# Only the explicitly selected fields in study.platform enter this stream.
REQUEST_TRACING = (
    os.getenv("REQUEST_TRACING", "1" if ENVIRONMENT != "development" else "0") == "1"
)
LOGGING["handlers"]["traces"] = {"class": "logging.StreamHandler"}
LOGGING["loggers"]["rumbo.trace"] = {
    "handlers": ["traces"],
    "level": "INFO",
    "propagate": False,
}
