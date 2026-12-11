from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from app.services import discovery_service
from app.services.capacity_alert_service import get_session_occupied_count
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.services.registration_service import (
    create_registration,
    expire_stale_reservations,
    get_hold_minutes,
)
from app.utils.datetime_utils import ensure_utc

public_bp = Blueprint("public", __name__)


def home():
    """Render the public landing page.

    The route itself is registered on the application object in
    :func:`app.create_app` so that ``url_for('home')`` keeps working across
    every template.  Signed-in staff and organizers belong in the portal,
    while the public site stays reachable from the sidebar and /public/events.
    """
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    expire_stale_reservations(commit=True)
    data = discovery_service.get_homepage_data(q=q, category=category)
    return render_template(
        "public/home.html",
        **data,
        hold_minutes=get_hold_minutes(),
    )


@public_bp.route("/public/events")
def public_events():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    expire_stale_reservations(commit=True)
    data = discovery_service.get_homepage_data(q=q, category=category)
    return render_template(
        "public/events.html",
        **data,
        hold_minutes=get_hold_minutes(),
    )


@public_bp.route("/public/events/<int:event_id>")
def public_event_detail(event_id):
    try:
        data = discovery_service.get_public_event(event_id)
    except NotFoundError:
        abort(404)

    expire_stale_reservations(commit=True)
    # Re-read occupancy after expiring stale holds so the numbers shown are
    # the numbers the server will actually use.
    data = discovery_service.get_public_event(event_id)
    return render_template(
        "public/event_detail.html",
        **data,
        hold_minutes=get_hold_minutes(),
    )


def _ics_escape(value: str | None) -> str:
    text = value or ""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


@public_bp.route("/public/events/<int:event_id>/calendar.ics")
def event_calendar(event_id):
    try:
        data = discovery_service.get_public_event(event_id)
    except NotFoundError:
        abort(404)

    event = data["event"]
    starts = ensure_utc(event.start_date).strftime("%Y%m%dT%H%M%SZ")
    ends = ensure_utc(event.end_date).strftime("%Y%m%dT%H%M%SZ")
    uid = f"event-{event.id}@busy-events"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Busy Infotech//Event Registration//EN",
        "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{ensure_utc(event.created_at).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{starts}",
        f"DTEND:{ends}",
        f"SUMMARY:{_ics_escape(event.title)}",
        f"DESCRIPTION:{_ics_escape(event.description or '')}",
        f"LOCATION:{_ics_escape(event.venue)}",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return Response(
        "\r\n".join(lines),
        mimetype="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="event-{event.id}.ics"'},
    )


@public_bp.route("/public/sessions/<int:session_id>/register", methods=["GET", "POST"])
def public_register(session_id):
    try:
        session_obj = discovery_service.get_public_session(session_id)
    except NotFoundError:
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
                f"Seat reserved! Please confirm within {get_hold_minutes()} minutes "
                "before the reservation expires.",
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
