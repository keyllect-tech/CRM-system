import os
from pathlib import Path
from urllib.parse import quote

STAGING_ENV_FILE = Path(__file__).resolve().parent.parent / ".env.staging"
STAGING_ENV_KEYS = {
    "STAGING_DB_HOST",
    "STAGING_DB_NAME",
    "STAGING_DB_USER",
    "STAGING_DB_PORT",
    "STAGING_DB_SSLMODE",
    "STAGING_DB_PASSWORD",
    "STAGING_DJANGO_SECRET_KEY",
}


def load_staging_env_file() -> None:
    if not STAGING_ENV_FILE.is_file():
        raise RuntimeError(
            "backend/.env.staging is missing; create it from the provided template."
        )

    for raw_line in STAGING_ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or key not in STAGING_ENV_KEYS:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_staging_env_file()

STAGING_DB_HOST = os.environ.get("STAGING_DB_HOST", "").strip()
STAGING_DB_NAME = os.environ.get("STAGING_DB_NAME", "").strip()
STAGING_DB_USER = os.environ.get("STAGING_DB_USER", "").strip()
STAGING_DB_PORT = os.environ.get("STAGING_DB_PORT", "").strip()
STAGING_DB_SSLMODE = os.environ.get("STAGING_DB_SSLMODE", "").strip().lower()
STAGING_DB_PASSWORD = os.environ.get("STAGING_DB_PASSWORD", "")
STAGING_DJANGO_SECRET_KEY = os.environ.get("STAGING_DJANGO_SECRET_KEY", "")

if not all(
    (
        STAGING_DB_HOST,
        STAGING_DB_NAME,
        STAGING_DB_USER,
        STAGING_DB_PORT,
        STAGING_DB_PASSWORD,
        STAGING_DJANGO_SECRET_KEY,
    )
):
    raise RuntimeError(
        "Fill in the staging database password and Django secret in backend/.env.staging."
    )

if (
    not STAGING_DB_HOST.lower().endswith(".pg.koyeb.app")
    or STAGING_DB_NAME != "storepcshop_staging"
    or STAGING_DB_USER != "storepcshop_staging_user"
    or STAGING_DB_PORT != "5432"
    or STAGING_DB_SSLMODE != "require"
):
    raise RuntimeError(
        "Staging database settings do not match the required Koyeb staging configuration."
    )

os.environ["DJANGO_SKIP_ROOT_ENV_FILE"] = "1"
os.environ["DJANGO_SETTINGS_MODULE"] = "config.staging_settings"
os.environ["DJANGO_DEBUG"] = "false"
os.environ["DJANGO_SECRET_KEY"] = STAGING_DJANGO_SECRET_KEY
os.environ["DJANGO_ALLOWED_HOSTS"] = "localhost,127.0.0.1"
os.environ["LAN_BIND_IP"] = "127.0.0.1"
os.environ["CORS_ALLOWED_ORIGINS"] = "http://localhost:5173,http://tauri.localhost"
os.environ["CSRF_TRUSTED_ORIGINS"] = (
    "http://localhost:5173,http://tauri.localhost"
)
os.environ["DATABASE_URL"] = (
    f"postgresql://{quote(STAGING_DB_USER, safe='')}:"
    f"{quote(STAGING_DB_PASSWORD, safe='')}@{STAGING_DB_HOST}:"
    f"{STAGING_DB_PORT}/{STAGING_DB_NAME}?sslmode={STAGING_DB_SSLMODE}"
)

from config.settings import *  # noqa: E402,F403

SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
