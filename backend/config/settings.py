import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent


def load_root_env_file() -> None:
    """Load simple KEY=VALUE entries from the repository-root .env without overwriting env."""
    env_file = BASE_DIR.parent / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key or not key.replace("_", "").isalnum():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        os.environ.setdefault(key, value)


if os.environ.get("DJANGO_SKIP_ROOT_ENV_FILE") != "1":
    load_root_env_file()


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [value.strip() for value in os.environ.get(name, default).split(",") if value.strip()]


def is_strong_secret_key(secret_key: str) -> bool:
    return (
        len(secret_key) >= 50
        and len(set(secret_key)) >= 5
        and not secret_key.startswith("django-insecure-")
    )


DEBUG = env_bool("DJANGO_DEBUG", False)
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "")
if not DEBUG and (
    not DATABASE_URL
    and (
        not POSTGRES_PASSWORD
        or POSTGRES_PASSWORD.strip().lower()
        in {"change-me-locally", "changeme", "password", "replace-me"}
    )
):
    raise RuntimeError(
        "Set DATABASE_URL or a non-placeholder POSTGRES_PASSWORD when DJANGO_DEBUG is disabled."
    )

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY must be configured when DJANGO_DEBUG is disabled.")
    SECRET_KEY = "local-development-only-change-me"
if not DEBUG and not is_strong_secret_key(SECRET_KEY):
    raise RuntimeError(
        "DJANGO_SECRET_KEY must be a strong random value of at least 50 characters in production."
    )

LAN_BIND_IP = os.environ.get("LAN_BIND_IP", "127.0.0.1").strip()
configured_allowed_hosts = env_list("DJANGO_ALLOWED_HOSTS")
if not DEBUG and not configured_allowed_hosts:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS must be explicitly configured in production.")
allowed_hosts = configured_allowed_hosts or ["localhost", "127.0.0.1"]
ALLOWED_HOSTS = list(
    dict.fromkeys(
        [
            *allowed_hosts,
            LAN_BIND_IP,
        ]
    )
)
if not DEBUG and "*" in ALLOWED_HOSTS:
    raise RuntimeError("Wildcard DJANGO_ALLOWED_HOSTS is not allowed in production.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "apps.core",
    "apps.businesses",
    "apps.organizations",
    "apps.customers",
    "apps.sales",
    "apps.activities",
    "apps.inventory",
    "apps.commerce",
    "apps.finance",
    "apps.service",
    "apps.operations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.businesses.middleware.BusinessAdminAccessMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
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
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


def build_database_config(
    database_url: str = "", *, debug: bool | None = None
) -> dict[str, object]:
    """Build PostgreSQL settings from DATABASE_URL or the local POSTGRES_* variables."""
    is_debug = DEBUG if debug is None else debug
    connection_max_age = int(os.environ.get("POSTGRES_CONN_MAX_AGE", "60"))
    if database_url:
        try:
            parsed_url = urlsplit(database_url)
            port = parsed_url.port
        except ValueError as exc:
            raise RuntimeError("DATABASE_URL is malformed.") from exc

        if parsed_url.scheme not in {"postgres", "postgresql"}:
            raise RuntimeError("DATABASE_URL must use a PostgreSQL scheme.")
        if (
            not parsed_url.hostname
            or not parsed_url.path.strip("/")
            or parsed_url.fragment
        ):
            raise RuntimeError(
                "DATABASE_URL must include a PostgreSQL host and database name and no fragment."
            )
        if not is_debug and (not parsed_url.username or parsed_url.password is None):
            raise RuntimeError(
                "Production DATABASE_URL must include PostgreSQL credentials."
            )

        options = {
            key.lower(): value
            for key, value in parse_qsl(parsed_url.query, keep_blank_values=True)
        }
        sslmode = options.get("sslmode", "").lower()
        if not is_debug:
            if sslmode and sslmode not in {"require", "verify-ca", "verify-full"}:
                raise RuntimeError("Production DATABASE_URL must require PostgreSQL SSL.")
            options["sslmode"] = sslmode or "require"

        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed_url.path.lstrip("/")),
            "USER": unquote(parsed_url.username or ""),
            "PASSWORD": unquote(parsed_url.password or ""),
            "HOST": parsed_url.hostname,
            "PORT": str(port or 5432),
            "CONN_MAX_AGE": connection_max_age,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"connect_timeout": 5, **options},
        }

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "crm"),
        "USER": os.environ.get("POSTGRES_USER", "crm"),
        "PASSWORD": POSTGRES_PASSWORD,
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": connection_max_age,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": 5},
    }


DATABASES = {"default": build_database_config(DATABASE_URL, debug=DEBUG)}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "Asia/Tashkent")
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CORS_ALLOWED_ORIGINS = list(
    dict.fromkeys([*env_list("CORS_ALLOWED_ORIGINS"), "http://tauri.localhost"])
)
if not DEBUG and "*" in CORS_ALLOWED_ORIGINS:
    raise RuntimeError("Wildcard CORS_ALLOWED_ORIGINS is not allowed in production.")
if not DEBUG and any(
    urlsplit(origin).scheme not in {"http", "https"} or not urlsplit(origin).netloc
    for origin in CORS_ALLOWED_ORIGINS
):
    raise RuntimeError("CORS_ALLOWED_ORIGINS must contain explicit HTTP(S) origins.")
CORS_ALLOW_CREDENTIALS = env_bool("CORS_ALLOW_CREDENTIALS", False)
STOREFRONT_CATALOG_ENABLED = env_bool("STOREFRONT_CATALOG_ENABLED", False)
STOREFRONT_ORDER_OWNER = os.environ.get("STOREFRONT_ORDER_OWNER", "").strip()
CORS_ALLOW_HEADERS = [*default_headers, "idempotency-key"]
CSRF_TRUSTED_ORIGINS = list(
    dict.fromkeys(
        [*env_list("CSRF_TRUSTED_ORIGINS"), f"https://{LAN_BIND_IP}"]
    )
)

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": int(os.environ.get("API_PAGE_SIZE", "50")),
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "30/minute", "user": "300/minute"},
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("JWT_ACCESS_MINUTES", "15"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "config.logging.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool(
        "SECURE_HSTS_INCLUDE_SUBDOMAINS", False
    )
