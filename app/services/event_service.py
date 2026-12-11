"""Event validation and persistence.

The first version of the project put event queries directly in the route
handlers.  I moved them here so that the same validation is used by event
create, event edit, the public discovery pages and the seed script.
"""

from urllib.parse import urlparse

from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.constants import (
    DEFAULT_EVENT_CATEGORY,
    EVENT_CATEGORIES,
    MAX_EVENT_DESCRIPTION_LENGTH,
)
from app.extensions import db
from app.models import Event
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.utils.datetime_utils import ensure_utc


def _clean_text(value: str | None) -> str:
    return (value or "").strip()


def _validate_cover_url(value: str | None) -> str | None:
    clean = _clean_text(value)
    if not clean:
        return None
    if len(clean) > 500:
        raise ValidationError("Cover image URL must be 500 characters or fewer.")
    parsed = urlparse(clean)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValidationError("Cover image URL must be a valid http(s) address.")
    return clean


def _validate_event_fields(
    *,
    title: str,
    description: str | None,
    venue: str,
    start_date,
    end_date,
    category: str,
    cover_image_url: str | None,
) -> dict:
    clean_title = _clean_text(title)
    clean_venue = _clean_text(venue)
    clean_description = _clean_text(description)
    clean_category = _clean_text(category) or DEFAULT_EVENT_CATEGORY

    if not clean_title:
        raise ValidationError("Event title is required.")
    if len(clean_title) > 200:
        raise ValidationError("Event title must be 200 characters or fewer.")
    if not clean_venue:
        raise ValidationError("Event venue is required.")
    if len(clean_venue) > 255:
        raise ValidationError("Event venue must be 255 characters or fewer.")
    if len(clean_description) > MAX_EVENT_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"Event description must be {MAX_EVENT_DESCRIPTION_LENGTH} characters or fewer."
        )
    if clean_category not in EVENT_CATEGORIES:
        raise ValidationError("Please choose a valid event category.")

    start_utc = ensure_utc(start_date)
    end_utc = ensure_utc(end_date)
    if start_utc is None or end_utc is None:
        raise ValidationError("Event start and end dates are required.")
    if end_utc <= start_utc:
        raise ValidationError("End date must be after start date.")

    return {
        "title": clean_title,
        "description": clean_description or None,
        "venue": clean_venue,
        "category": clean_category,
        "cover_image_url": _validate_cover_url(cover_image_url),
        "start_date": start_utc,
        "end_date": end_utc,
    }


def _ensure_actor_is_organizer(actor) -> None:
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can manage events.")


def _ensure_sessions_still_fit(event: Event, start_date, end_date) -> None:
    """Refuse an event edit that would leave its sessions outside the event."""
    for session_obj in event.sessions:
        session_start = ensure_utc(session_obj.start_time)
        session_end = ensure_utc(session_obj.end_time)
        if session_start < start_date or session_end > end_date:
            raise ConflictError(
                f"Session '{session_obj.title}' would fall outside the new event dates. "
                "Edit or remove that session first."
            )


def list_events(
    *,
    include_archived: bool = False,
    q: str = "",
    category: str = "",
):
    query = Event.query.options(selectinload(Event.sessions))
    if not include_archived:
        query = query.filter(Event.is_archived.is_(False))
    else:
        query = query.filter(Event.is_archived.is_(True))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Event.title.ilike(pattern),
                Event.venue.ilike(pattern),
                Event.description.ilike(pattern),
            )
        )
    if category and category in EVENT_CATEGORIES:
        query = query.filter(Event.category == category)

    return query.order_by(Event.start_date.asc()).all()


def get_event(event_id: int) -> Event:
    event = db.session.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found.")
    return event


def create_event(
    *,
    actor,
    title: str,
    description: str | None,
    venue: str,
    start_date,
    end_date,
    category: str = DEFAULT_EVENT_CATEGORY,
    cover_image_url: str | None = None,
) -> Event:
    _ensure_actor_is_organizer(actor)
    fields = _validate_event_fields(
        title=title,
        description=description,
        venue=venue,
        start_date=start_date,
        end_date=end_date,
        category=category,
        cover_image_url=cover_image_url,
    )

    event = Event(created_by=actor.id, **fields)
    try:
        db.session.add(event)
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ConflictError("Unable to create the event because of a database conflict.") from exc
    return event


def update_event(
    *,
    actor,
    event_id: int,
    title: str,
    description: str | None,
    venue: str,
    start_date,
    end_date,
    category: str,
    cover_image_url: str | None = None,
) -> Event:
    _ensure_actor_is_organizer(actor)
    event = get_event(event_id)
    if event.is_archived:
        raise ConflictError("Archived events cannot be edited.")

    fields = _validate_event_fields(
        title=title,
        description=description,
        venue=venue,
        start_date=start_date,
        end_date=end_date,
        category=category,
        cover_image_url=cover_image_url,
    )
    _ensure_sessions_still_fit(event, fields["start_date"], fields["end_date"])

    for key, value in fields.items():
        setattr(event, key, value)

    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ConflictError("Unable to update the event because of a database conflict.") from exc
    return event


def set_event_archived(*, actor, event_id: int, archived: bool) -> Event:
    _ensure_actor_is_organizer(actor)
    event = get_event(event_id)
    event.is_archived = archived
    db.session.commit()
    return event


def event_session_summary(event: Event) -> dict:
    """Small summary used by event cards and the public detail page."""
    sessions = [s for s in event.sessions]
    capacity = sum(s.capacity for s in sessions)
    occupied = 0
    for session_obj in sessions:
        occupied += sum(
            1
            for reg in session_obj.registrations
            if reg.status in {"reserved", "confirmed", "checked_in"}
        )
    return {
        "session_count": len(sessions),
        "capacity": capacity,
        "occupied": occupied,
        "remaining": max(0, capacity - occupied),
        "is_full": capacity > 0 and occupied >= capacity,
    }
