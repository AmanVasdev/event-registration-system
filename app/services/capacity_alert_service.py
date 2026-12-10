from sqlalchemy import func

from app.extensions import db
from app.models import CapacityAlert, Event, Registration, Session
from app.services.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.utils.datetime_utils import utcnow

OCCUPYING_STATUSES = ("reserved", "confirmed", "checked_in")


def get_session_occupied_count(session_id: int) -> int:
    """Return number of seats currently occupied in a session."""
    return (
        db.session.query(func.count(Registration.id))
        .filter(
            Registration.session_id == session_id,
            Registration.status.in_(OCCUPYING_STATUSES),
        )
        .scalar()
        or 0
    )


def sync_capacity_alert(session_obj: Session) -> None:
    """Create or resolve a CapacityAlert based on current session occupancy.

    - If occupied >= capacity and event is active: ensure an unresolved alert exists.
      If a previous alert was dismissed (but later resolved when capacity opened up),
      a brand-new unresolved alert is created so it reappears.
    - If occupied < capacity: resolve any unresolved alert so a future fill-up
      can trigger a fresh alert.
    """
    occupied = get_session_occupied_count(session_obj.id)
    unresolved = CapacityAlert.query.filter(
        CapacityAlert.session_id == session_obj.id,
        CapacityAlert.resolved_at.is_(None),
    ).first()

    if occupied >= session_obj.capacity:
        if unresolved is None:
            db.session.add(CapacityAlert(session_id=session_obj.id))
    else:
        if unresolved is not None:
            unresolved.resolved_at = utcnow()


def dismiss_capacity_alert(alert_id: int, actor) -> CapacityAlert:
    """Dismiss an unresolved capacity alert (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can dismiss capacity alerts.")

    alert = db.session.get(CapacityAlert, alert_id)
    if alert is None:
        raise NotFoundError("Capacity alert not found.")

    if alert.resolved_at is not None:
        raise ValidationError("This capacity alert has already been resolved.")

    if alert.dismissed_at is not None:
        raise ValidationError("This capacity alert is already dismissed.")

    alert.dismissed_at = utcnow()
    db.session.commit()
    return alert


def list_alerts_for_organizer():
    """Return active (unresolved & undismissed), dismissed, and recent resolved alerts."""
    active_alerts = (
        CapacityAlert.query.join(Session, CapacityAlert.session_id == Session.id)
        .join(Event, Session.event_id == Event.id)
        .filter(
            CapacityAlert.resolved_at.is_(None),
            CapacityAlert.dismissed_at.is_(None),
            Event.is_archived.is_(False),
        )
        .order_by(CapacityAlert.created_at.desc())
        .all()
    )

    dismissed_alerts = (
        CapacityAlert.query.join(Session, CapacityAlert.session_id == Session.id)
        .join(Event, Session.event_id == Event.id)
        .filter(
            CapacityAlert.resolved_at.is_(None),
            CapacityAlert.dismissed_at.is_not(None),
            Event.is_archived.is_(False),
        )
        .order_by(CapacityAlert.dismissed_at.desc())
        .all()
    )

    resolved_alerts = (
        CapacityAlert.query.join(Session, CapacityAlert.session_id == Session.id)
        .filter(CapacityAlert.resolved_at.is_not(None))
        .order_by(CapacityAlert.resolved_at.desc())
        .limit(25)
        .all()
    )

    return {
        "active": active_alerts,
        "dismissed": dismissed_alerts,
        "resolved": resolved_alerts,
    }
