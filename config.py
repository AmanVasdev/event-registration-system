import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean environment variable without being surprised by casing."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _normalize_database_url(url: str | None) -> str | None:
    """Return a SQLAlchemy URL that explicitly uses the installed psycopg 3 driver.

    Render, Neon, Heroku and many other providers hand out ``postgres://`` or
    ``postgresql://`` URLs.  This project installs psycopg (version 3), so the
    driver is named explicitly rather than left to SQLAlchemy's historical
    default of psycopg2.  That makes local, test and production connections use
    the same driver and removes a common deployment failure mode.
    """
    if not url:
        return url

    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]

    # Leave an explicitly requested driver alone.  Only add psycopg when the
    # provider gave us a driver-less PostgreSQL URL.
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]

    return url


def _is_render() -> bool:
    return _env_bool("RENDER", default=False)


class Config:
    # Core
    SECRET_KEY = os.getenv("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = _normalize_database_url(os.getenv("DATABASE_URL"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    # Business rules
    RESERVATION_HOLD_MINUTES = int(os.getenv("RESERVATION_HOLD_MINUTES", "15"))
    APP_TIMEZONE = os.getenv("APP_TIMEZONE", "UTC")

    # Sessions and cookies.  Render terminates TLS for us, so secure cookies are
    # enabled there by default.  Local development over plain HTTP can disable
    # them with SESSION_COOKIE_SECURE=false.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", default=_is_render())
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_SECURE = _env_bool("REMEMBER_COOKIE_SECURE", default=_is_render())
    REMEMBER_COOKIE_DURATION = timedelta(days=14)
    SESSION_PROTECTION = "basic"
    WTF_CSRF_TIME_LIMIT = 3600

    # Uploads and logging
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    TRUST_PROXY = _env_bool("TRUST_PROXY", default=_is_render())
