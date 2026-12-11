from datetime import timedelta
import threading

from email_validator import EmailNotValidError, validate_email
from flask import current_app
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Event,
    Registration,
    RegistrationHistory,
    Session,
    StaffAssignment,
)
from app.services.capacity_alert_service import (
    OCCUPYING_STATUSES,
    get_session_occupied_count,
    sync_capacity_alert,
)
from app.services.exceptions import (
    ConflictError,
    DuplicateRegistrationError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.services.staff_assignment_service import user_can_access_session
from app.utils.datetime_utils import ensure_utc, utcnow

VALID_STATUSES = ("reserved", "confirmed", "checked_in", "cancelled", "expired")

ALLOWED_TRANSITIONS = {
    "reserved": {"confirmed", "cancelled", "expired"},
    "confirmed": {"checked_in", "cancelled"},
    "checked_in": set(),
    "cancelled": set(),
    "expired": set(),
}

# SQLite ignores SELECT ... FOR UPDATE; this per-process lock prevents SQLite test threads
# from racing between capacity check and insert while PostgreSQL uses row locks.
_sqlite_session_locks: dict[int, threading.Lock] = {}
_sqlite_locks_guard = threading.Lock()


def _get_sqlite_session_lock(session_id: int) -> threading.Lock:
    with _sqlite_locks_guard:
        if session_id not in _sqlite_session_locks:
            _sqlite_session_locks[session_id] = threading.Lock()
        return _sqlite_session_locks[session_id]


def _is_sqlite() -> bool:
    return db.engine.dialect.name == "sqlite"


def normalize_and_validate_email(raw_email: str) -> str:
    if not raw_email or not raw_email.strip():
        raise ValidationError("Attendee email is required.")
    try:
        info = validate_email(raw_email.strip(), check_deliverability=False)
        return info.normalized.lower()
    except EmailNotValidError as exc:
        raise ValidationError(f"Invalid email address: {exc}") from exc


def get_hold_minutes() -> int:
    try:
        return max(1, int(current_app.config.get("RESERVATION_HOLD_MINUTES", 15)))
    except (RuntimeError, TypeError, ValueError):
        return 15


def expire_stale_reservations(session_id: int | None = None, commit: bool = True) -> int:
    """Mark overdue 'reserved' registrations as 'expired' and free their seats."""
    now = utcnow()
    query = Registration.query.filter(
        Registration.status == "reserved",
        Registration.expires_at.is_not(None),
        Registration.expires_at <= now,
    )
    if session_id is not None:
        query = query.filter(Registration.session_id == session_id)
    if not _is_sqlite():
        # Two Gunicorn workers can sweep at the same time.  Skip a row that
        # another transaction is already expiring instead of adding a second
        # audit entry for the same reservation.
        query = query.with_for_update(skip_locked=True)

    stale = query.all()
    if not stale:
        return 0

    affected_sessions: dict[int, Session] = {}
    for reg in stale:
        reg.status = "expired"
        reg.expired_at = now
        db.session.add(
            RegistrationHistory(
                registration_id=reg.id,
                old_status="reserved",
                new_status="expired",
                changed_by=None,
                note="Reservation holding window expired automatically.",
                changed_at=now,
            )
        )
        affected_sessions[reg.session_id] = reg.session

    db.session.flush()
    for sess in affected_sessions.values():
        sync_capacity_alert(sess)

    if commit:
        db.session.commit()
    return len(stale)


def _lock_session_row(session_id: int) -> Session:
    stmt = select(Session).where(Session.id == session_id).with_for_update()
    session_obj = db.session.execute(stmt).scalar_one_or_none()
    if session_obj is None:
        raise NotFoundError("Session not found.")
    return session_obj


def create_registration_in_tx(
    session_id: int,
    attendee_name: str,
    attendee_email: str,
    actor=None,
    note: str | None = None,
) -> Registration:
    """Core transactional registration creation (expects caller or wrapper to commit)."""
    if not attendee_name or not attendee_name.strip():
        raise ValidationError("Attendee name is required.")
    clean_name = attendee_name.strip()
    if len(clean_name) > 120:
        raise ValidationError("Attendee name must be 120 characters or fewer.")

    clean_email = normalize_and_validate_email(attendee_email)
    if len(clean_email) > 255:
        raise ValidationError("Attendee email must be 255 characters or fewer.")

    session_obj = _lock_session_row(session_id)
    if session_obj.event.is_archived:
        raise ConflictError("Cannot register for a session in an archived event.")

    expire_stale_reservations(session_id=session_obj.id, commit=False)

    existing = Registration.query.filter(
        Registration.session_id == session_obj.id,
        Registration.attendee_email == clean_email,
        Registration.status.in_(OCCUPYING_STATUSES),
    ).first()
    if existing is not None:
        raise DuplicateRegistrationError(
            f"{clean_email} already has an active registration ({existing.status}) for this session."
        )

    occupied = get_session_occupied_count(session_obj.id)
    if occupied >= session_obj.capacity:
        sync_capacity_alert(session_obj)
        raise ConflictError("This session is already at full capacity.")

    now = utcnow()
    expires_at = now + timedelta(minutes=get_hold_minutes())
    reg = Registration(
        session_id=session_obj.id,
        attendee_name=clean_name,
        attendee_email=clean_email,
        status="reserved",
        reserved_at=now,
        expires_at=expires_at,
        created_at=now,
    )
    db.session.add(reg)
    db.session.flush()

    default_note = (
        note.strip()
        if note and note.strip()
        else ("Created by staff/organizer." if actor else "Public reservation created.")
    )
    db.session.add(
        RegistrationHistory(
            registration_id=reg.id,
            old_status=None,
            new_status="reserved",
            changed_by=actor.id if actor else None,
            note=default_note,
            changed_at=now,
        )
    )
    db.session.flush()
    sync_capacity_alert(session_obj)
    return reg


def create_registration(
    session_id: int,
    attendee_name: str,
    attendee_email: str,
    actor=None,
    note: str | None = None,
) -> Registration:
    """Create a new reservation with row-level locking to prevent overbooking."""
    if actor is not None and not user_can_access_session(actor, session_id):
        raise PermissionDeniedError("You are not authorized to register attendees for this session.")

    def _run():
        try:
            reg = create_registration_in_tx(
                session_id=session_id,
                attendee_name=attendee_name,
                attendee_email=attendee_email,
                actor=actor,
                note=note,
            )
            db.session.commit()
            return reg
        except IntegrityError as exc:
            db.session.rollback()
            raise DuplicateRegistrationError(
                "This email already has an active registration for this session."
            ) from exc
        except Exception:
            db.session.rollback()
            raise

    if _is_sqlite():
        with _get_sqlite_session_lock(session_id):
            return _run()
    return _run()


def _explain_illegal_transition(old_status: str, new_status: str) -> str:
    if new_status not in VALID_STATUSES:
        return f"'{new_status}' is not a valid registration status."
    if old_status == new_status:
        return f"Registration is already '{old_status}'."
    if old_status == "checked_in":
        return "Checked-in registrations cannot be cancelled or moved to another status."
    if old_status in ("cancelled", "expired"):
        return f"A {old_status} registration is terminal and cannot be changed to '{new_status}'."
    if old_status == "reserved" and new_status == "checked_in":
        return "A reserved registration must be confirmed before it can be checked in."
    if old_status == "confirmed" and new_status == "expired":
        return "Confirmed registrations cannot expire."
    return f"Cannot transition registration from '{old_status}' to '{new_status}'."


def transition_registration_status(
    registration_id: int,
    new_status: str,
    actor,
    note: str | None = None,
) -> Registration:
    """Transition a registration through legal lifecycle states with audit logging."""
    reg = db.session.get(Registration, registration_id)
    if reg is None:
        raise NotFoundError("Registration not found.")

    if not user_can_access_session(actor, reg.session_id):
        raise PermissionDeniedError("You are not authorized to manage registrations for this session.")

    def _run():
        try:
            session_obj = _lock_session_row(reg.session_id)
            expire_stale_reservations(session_id=session_obj.id, commit=False)
            db.session.refresh(reg)

            old_status = reg.status
            if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
                db.session.commit()  # persist any expiry that just occurred
                raise ConflictError(_explain_illegal_transition(old_status, new_status))

            now = utcnow()
            reg.status = new_status
            if new_status == "confirmed":
                reg.confirmed_at = now
                reg.expires_at = None
            elif new_status == "checked_in":
                reg.checked_in_at = now
                reg.expires_at = None
            elif new_status == "cancelled":
                reg.cancelled_at = now
                reg.expires_at = None
            elif new_status == "expired":
                reg.expired_at = now

            db.session.add(
                RegistrationHistory(
                    registration_id=reg.id,
                    old_status=old_status,
                    new_status=new_status,
                    changed_by=actor.id if actor else None,
                    note=note.strip() if note and note.strip() else None,
                    changed_at=now,
                )
            )
            db.session.flush()
            sync_capacity_alert(session_obj)
            db.session.commit()
            return reg
        except Exception:
            db.session.rollback()
            raise

    if _is_sqlite():
        with _get_sqlite_session_lock(reg.session_id):
            return _run()
    return _run()


def add_registration_note(registration_id: int, note: str, actor) -> RegistrationHistory:
    """Append an immutable staff/organizer note to a registration's audit timeline."""
    reg = db.session.get(Registration, registration_id)
    if reg is None:
        raise NotFoundError("Registration not found.")

    if not user_can_access_session(actor, reg.session_id):
        raise PermissionDeniedError("You are not authorized to add notes to this registration.")

    clean_note = (note or "").strip()
    if not clean_note:
        raise ValidationError("Note text cannot be empty.")

    entry = RegistrationHistory(
        registration_id=reg.id,
        old_status=reg.status,
        new_status=reg.status,
        changed_by=actor.id,
        note=clean_note,
        changed_at=utcnow(),
    )
    db.session.add(entry)
    db.session.commit()
    return entry


def get_registration_detail(registration_id: int, actor) -> tuple[Registration, list[RegistrationHistory]]:
    """Fetch registration and its immutable chronological timeline."""
    reg = db.session.get(Registration, registration_id)
    if reg is None:
        raise NotFoundError("Registration not found.")

    if not user_can_access_session(actor, reg.session_id):
        raise PermissionDeniedError("You are not authorized to view this registration.")

    expire_stale_reservations(session_id=reg.session_id, commit=True)
    db.session.refresh(reg)

    history_items = (
        RegistrationHistory.query.filter_by(registration_id=reg.id)
        .order_by(RegistrationHistory.changed_at.asc(), RegistrationHistory.id.asc())
        .all()
    )
    return reg, history_items


def search_registrations(
    actor,
    q: str = "",
    event_id: int | None = None,
    session_id: int | None = None,
    status: str = "",
    sort: str = "reserved_desc",
    page: int = 1,
    per_page: int = 20,
):
    """Server-side search, filter, sort, and pagination of registrations scoped to user role."""
    expire_stale_reservations(commit=True)

    query = (
        Registration.query.join(Session, Registration.session_id == Session.id)
        .join(Event, Session.event_id == Event.id)
        .filter(Event.is_archived.is_(False))
    )

    if actor.role == "staff":
        query = query.join(
            StaffAssignment,
            StaffAssignment.session_id == Session.id,
        ).filter(StaffAssignment.user_id == actor.id)
    elif actor.role != "organizer":
        raise PermissionDeniedError("Unauthorized role.")

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Registration.attendee_name.ilike(pattern),
                Registration.attendee_email.ilike(pattern),
            )
        )

    if event_id:
        query = query.filter(Session.event_id == event_id)
    if session_id:
        query = query.filter(Registration.session_id == session_id)
    if status and status in VALID_STATUSES:
        query = query.filter(Registration.status == status)

    sort_map = {
        "reserved_desc": (Registration.reserved_at.desc(), Registration.id.desc()),
        "reserved_asc": (Registration.reserved_at.asc(), Registration.id.asc()),
        "status_asc": (Registration.status.asc(), Registration.reserved_at.desc()),
        "status_desc": (Registration.status.desc(), Registration.reserved_at.desc()),
        "session_asc": (Session.title.asc(), Registration.reserved_at.desc()),
        "session_desc": (Session.title.desc(), Registration.reserved_at.desc()),
    }
    order_clauses = sort_map.get(sort, sort_map["reserved_desc"])
    query = query.order_by(*order_clauses)

    page = max(1, page)
    per_page = max(1, min(100, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return pagination


def get_session_registrations(session_id: int, actor) -> list[Registration]:
    """Return all registrations for a session after expiring stale reservations."""
    if not user_can_access_session(actor, session_id):
        raise PermissionDeniedError("You are not authorized to view registrations for this session.")
    expire_stale_reservations(session_id=session_id, commit=True)
    return (
        Registration.query.filter_by(session_id=session_id)
        .order_by(Registration.reserved_at.desc(), Registration.id.desc())
        .all()
    )


def get_remaining_hold_seconds(reg: Registration) -> int | None:
    if reg.status != "reserved" or reg.expires_at is None:
        return None
    diff = int((ensure_utc(reg.expires_at) - utcnow()).total_seconds())
    return max(0, diff)
