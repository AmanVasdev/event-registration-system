from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app


def get_app_timezone() -> ZoneInfo:
    """Return the configured application timezone, defaulting to UTC."""
    tz_name = "UTC"
    try:
        tz_name = current_app.config.get("APP_TIMEZONE", "UTC") or "UTC"
    except RuntimeError:
        pass

    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def utcnow() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize a naive or aware datetime to timezone-aware UTC.

    Naive datetimes coming back from SQLite or legacy inputs are treated as UTC.
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_form_datetime(raw_value: str) -> datetime:
    """Parse an HTML datetime-local string into a timezone-aware UTC datetime."""
    parsed = datetime.fromisoformat(raw_value.strip())
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=get_app_timezone())
    return parsed.astimezone(timezone.utc)


def to_app_tz(dt: datetime | None) -> datetime | None:
    """Convert a datetime to the configured application timezone."""
    if dt is None:
        return None
    return ensure_utc(dt).astimezone(get_app_timezone())


def format_dt(dt: datetime | None, fmt: str = "%d %b %Y, %I:%M %p") -> str:
    """Format a datetime for display in the application timezone."""
    localized = to_app_tz(dt)
    if localized is None:
        return "—"
    return localized.strftime(fmt)


def format_dt_input(dt: datetime | None) -> str:
    """Format a datetime for an HTML datetime-local input value."""
    localized = to_app_tz(dt)
    if localized is None:
        return ""
    return localized.strftime("%Y-%m-%dT%H:%M")
