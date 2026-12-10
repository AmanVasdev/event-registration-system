from flask import Blueprint, abort, flash, render_template, request

from app.extensions import db
from app.models import Event, Session
from app.services.capacity_alert_service import get_session_occupied_count
from app.services.exceptions import ConflictError, NotFoundError, ValidationError
from app.services.registration_service import (
    create_registration,
    expire_stale_reservations,
    get_hold_minutes,
)
from app.services.session_service import get_sessions_with_stats

public_bp = Blueprint("public", __name__)


@public_bp.route("/public/events")
def public_events():
    expire_stale_reservations(commit=True)
    events = (
        Event.query.filter_by(is_archived=False)
        .order_by(Event.start_date.asc())
        .all()
    )
    sessions_by_event = {}
    for ev in events:
        sessions_by_event[ev.id] = get_sessions_with_stats(event_id=ev.id, include_archived=False)

    return render_template(
        "public/events.html",
        events=events,
        sessions_by_event=sessions_by_event,
        hold_minutes=get_hold_minutes(),
    )


@public_bp.route("/public/sessions/<int:session_id>/register", methods=["GET", "POST"])
def public_register(session_id):
    session_obj = db.session.get(Session, session_id)
    if session_obj is None or session_obj.event.is_archived:
        abort(404)

    expire_stale_reservations(session_id=session_obj.id, commit=True)
    occupied = get_session_occupied_count(session_obj.id)
    remaining = max(0, session_obj.capacity - occupied)

    created_registration = None
    if request.method == "POST":
        attendee_name = request.form.get("attendee_name", "")
        attendee_email = request.form.get("attendee_email", "")

        try:
            created_registration = create_registration(
                session_id=session_obj.id,
                attendee_name=attendee_name,
                attendee_email=attendee_email,
                actor=None,
                note="Public self-service reservation.",
            )
            occupied = get_session_occupied_count(session_obj.id)
            remaining = max(0, session_obj.capacity - occupied)
            flash(
                f"Seat reserved! Please confirm within {get_hold_minutes()} minutes before the reservation expires.",
                "success",
            )
        except NotFoundError:
            abort(404)
        except (ValidationError, ConflictError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "public/register.html",
        session_obj=session_obj,
        occupied=occupied,
        remaining=remaining,
        hold_minutes=get_hold_minutes(),
        created_registration=created_registration,
    )
