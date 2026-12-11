from datetime import datetime

from sqlalchemy import func

from app.constants import MAX_SESSION_CAPACITY
from app.extensions import db
from app.models import CapacityAlert, Event, Registration, Session, StaffAssignment
from app.services.capacity_alert_service import (
    OCCUPYING_STATUSES,
    get_session_occupied_count,
    sync_capacity_alert,
)
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.utils.datetime_utils import ensure_utc


def _validate_session_fields(
    event: Event,
    title: str,
    location: str,
    start_time: datetime,
    end_time: datetime,
    capacity: int,
    occupied_count: int = 0,
) -> tuple[datetime, datetime]:
    if not title or not title.strip():
        raise ValidationError("Session title is required.")
    if len(title.strip()) > 200:
        raise ValidationError("Session title must be 200 characters or fewer.")
    if not location or not location.strip():
        raise ValidationError("Session location is required.")
    if len(location.strip()) > 255:
        raise ValidationError("Session location must be 255 characters or fewer.")
    if capacity is None or capacity <= 0:
        raise ValidationError("Session capacity must be a positive whole number.")
    if capacity > MAX_SESSION_CAPACITY:
        raise ValidationError(
            f"Session capacity must be {MAX_SESSION_CAPACITY:,} or fewer."
        )
    if capacity < occupied_count:
        raise ConflictError(
            f"Capacity cannot be less than currently occupied seats ({occupied_count})."
        )

    start_utc = ensure_utc(start_time)
    end_utc = ensure_utc(end_time)
    event_start = ensure_utc(event.start_date)
    event_end = ensure_utc(event.end_date)

    if end_utc <= start_utc:
        raise ValidationError("Session end time must be after start time.")

    if start_utc < event_start or end_utc > event_end:
        raise ValidationError(
            "Session start and end times must fall within the parent event's start and end dates."
        )

    return start_utc, end_utc


def create_session(
    event_id: int,
    title: str,
    description: str | None,
    location: str,
    start_time: datetime,
    end_time: datetime,
    capacity: int,
    actor,
) -> Session:
    """Create a new session under an active event (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can create sessions.")

    event = db.session.get(Event, event_id)
    if event is None:
        raise NotFoundError("Event not found.")
    if event.is_archived:
        raise ConflictError("Cannot add sessions to an archived event.")

    start_utc, end_utc = _validate_session_fields(
        event=event,
        title=title,
        location=location,
        start_time=start_time,
        end_time=end_time,
        capacity=capacity,
    )

    session_obj = Session(
        event_id=event.id,
        title=title.strip(),
        description=description.strip() if description and description.strip() else None,
        location=location.strip(),
        start_time=start_utc,
        end_time=end_utc,
        capacity=capacity,
    )
    db.session.add(session_obj)
    db.session.commit()
    return session_obj


def update_session(
    session_id: int,
    title: str,
    description: str | None,
    location: str,
    start_time: datetime,
    end_time: datetime,
    capacity: int,
    actor,
) -> Session:
    """Update an existing session (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can edit sessions.")

    session_obj = db.session.get(Session, session_id, with_for_update=True)
    if session_obj is None:
        raise NotFoundError("Session not found.")
    if session_obj.event.is_archived:
        raise ConflictError("Cannot edit sessions of an archived event.")

    occupied = get_session_occupied_count(session_obj.id)
    start_utc, end_utc = _validate_session_fields(
        event=session_obj.event,
        title=title,
        location=location,
        start_time=start_time,
        end_time=end_time,
        capacity=capacity,
        occupied_count=occupied,
    )

    session_obj.title = title.strip()
    session_obj.description = description.strip() if description and description.strip() else None
    session_obj.location = location.strip()
    session_obj.start_time = start_utc
    session_obj.end_time = end_utc
    session_obj.capacity = capacity

    db.session.flush()
    sync_capacity_alert(session_obj)
    db.session.commit()
    return session_obj


def delete_session(session_id: int, actor) -> int:
    """Delete a session that has no registrations (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can delete sessions.")

    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")
    if session_obj.event.is_archived:
        raise ConflictError("Cannot delete sessions from an archived event.")

    reg_count = (
        db.session.query(func.count(Registration.id))
        .filter(Registration.session_id == session_obj.id)
        .scalar()
        or 0
    )
    if reg_count > 0:
        raise ConflictError(
            "Cannot delete a session that already has registrations. Cancel registrations or archive the event instead."
        )

    event_id = session_obj.event_id
    StaffAssignment.query.filter_by(session_id=session_obj.id).delete()
    CapacityAlert.query.filter_by(session_id=session_obj.id).delete()
    db.session.delete(session_obj)
    db.session.commit()
    return event_id


def get_session_for_user(session_id: int, actor) -> Session:
    """Fetch a session and verify the user is authorized to access it."""
    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")

    role = getattr(actor, "role", None)
    if role == "organizer":
        return session_obj

    if role == "staff":
        assigned = StaffAssignment.query.filter_by(
            user_id=actor.id,
            session_id=session_obj.id,
        ).first()
        if assigned is not None and not session_obj.event.is_archived:
            return session_obj

    raise PermissionDeniedError("You are not authorized to access this session.")


def get_sessions_with_stats(event_id: int | None = None, staff_user_id: int | None = None, include_archived: bool = False):
    """Return list of dicts with session, occupied_count, remaining_seats, and staff_count."""
    query = Session.query.join(Event, Session.event_id == Event.id)
    if not include_archived:
        query = query.filter(Event.is_archived.is_(False))
    if event_id is not None:
        query = query.filter(Session.event_id == event_id)
    if staff_user_id is not None:
        query = query.join(StaffAssignment, StaffAssignment.session_id == Session.id).filter(
            StaffAssignment.user_id == staff_user_id
        )

    sessions = query.order_by(Session.start_time.asc()).all()
    if not sessions:
        return []

    session_ids = [s.id for s in sessions]

    occupied_rows = (
        db.session.query(Registration.session_id, func.count(Registration.id))
        .filter(
            Registration.session_id.in_(session_ids),
            Registration.status.in_(OCCUPYING_STATUSES),
        )
        .group_by(Registration.session_id)
        .all()
    )
    occupied_map = dict(occupied_rows)

    staff_rows = (
        db.session.query(StaffAssignment.session_id, func.count(StaffAssignment.id))
        .filter(StaffAssignment.session_id.in_(session_ids))
        .group_by(StaffAssignment.session_id)
        .all()
    )
    staff_map = dict(staff_rows)

    results = []
    for s in sessions:
        occupied = occupied_map.get(s.id, 0)
        duration_minutes = int((ensure_utc(s.end_time) - ensure_utc(s.start_time)).total_seconds() // 60)
        results.append(
            {
                "session": s,
                "occupied": occupied,
                "remaining": max(0, s.capacity - occupied),
                "is_full": occupied >= s.capacity,
                "staff_count": staff_map.get(s.id, 0),
                "duration_minutes": duration_minutes,
            }
        )
    return results
