from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from urllib.parse import urlsplit

from app.models import Event, Session, StaffAssignment
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.services.registration_service import (
    ALLOWED_TRANSITIONS,
    VALID_STATUSES,
    add_registration_note,
    create_registration,
    get_registration_detail,
    get_remaining_hold_seconds,
    search_registrations,
    transition_registration_status,
)
from app.services.session_service import get_sessions_with_stats

registrations_bp = Blueprint("registrations", __name__)


@registrations_bp.route("/registrations")
@login_required
def list_registrations():
    q = request.args.get("q", "").strip()
    event_id = request.args.get("event_id", type=int)
    session_id = request.args.get("session_id", type=int)
    status = request.args.get("status", "").strip()
    sort = request.args.get("sort", "reserved_desc").strip()
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 20, type=int)

    try:
        pagination = search_registrations(
            actor=current_user,
            q=q,
            event_id=event_id,
            session_id=session_id,
            status=status,
            sort=sort,
            page=page,
            per_page=per_page,
        )
    except PermissionDeniedError:
        abort(403)

    if current_user.role == "organizer":
        events = Event.query.filter_by(is_archived=False).order_by(Event.start_date.asc()).all()
        sessions = (
            Session.query.join(Event, Session.event_id == Event.id)
            .filter(Event.is_archived.is_(False))
            .order_by(Session.start_time.asc())
            .all()
        )
    else:
        sessions = (
            Session.query.join(Event, Session.event_id == Event.id)
            .join(StaffAssignment, StaffAssignment.session_id == Session.id)
            .filter(Event.is_archived.is_(False), StaffAssignment.user_id == current_user.id)
            .order_by(Session.start_time.asc())
            .all()
        )
        event_ids = {s.event_id for s in sessions}
        events = (
            Event.query.filter(Event.id.in_(event_ids), Event.is_archived.is_(False))
            .order_by(Event.start_date.asc())
            .all()
            if event_ids
            else []
        )

    return render_template(
        "registrations/list.html",
        pagination=pagination,
        registrations=pagination.items,
        events=events,
        sessions=sessions,
        statuses=VALID_STATUSES,
        filters={
            "q": q,
            "event_id": event_id,
            "session_id": session_id,
            "status": status,
            "sort": sort,
            "per_page": per_page,
        },
    )


@registrations_bp.route("/registrations/create", methods=["GET", "POST"])
@login_required
def create_registration_route():
    if current_user.role == "organizer":
        accessible_stats = get_sessions_with_stats(include_archived=False)
    elif current_user.role == "staff":
        accessible_stats = get_sessions_with_stats(
            staff_user_id=current_user.id,
            include_archived=False,
        )
    else:
        abort(403)

    selected_session_id = request.values.get("session_id", type=int)

    if request.method == "POST":
        session_id = request.form.get("session_id", type=int)
        attendee_name = request.form.get("attendee_name", "")
        attendee_email = request.form.get("attendee_email", "")
        note = request.form.get("note", "")

        if not session_id:
            flash("Please select a session.", "danger")
            return render_template(
                "registrations/create.html",
                session_stats=accessible_stats,
                selected_session_id=selected_session_id,
            )

        try:
            reg = create_registration(
                session_id=session_id,
                attendee_name=attendee_name,
                attendee_email=attendee_email,
                actor=current_user,
                note=note,
            )
            flash("Registration reserved successfully!", "success")
            return redirect(url_for("registrations.registration_detail", reg_id=reg.id))
        except NotFoundError:
            abort(404)
        except PermissionDeniedError:
            abort(403)
        except (ValidationError, ConflictError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "registrations/create.html",
        session_stats=accessible_stats,
        selected_session_id=selected_session_id,
    )


@registrations_bp.route("/registrations/<int:reg_id>")
@login_required
def registration_detail(reg_id):
    try:
        reg, history_items = get_registration_detail(reg_id, current_user)
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)

    # Interactive staff/organizer transitions exclude automatic 'expired'
    available_actions = [
        target
        for target in sorted(ALLOWED_TRANSITIONS.get(reg.status, set()))
        if target != "expired"
    ]
    remaining_hold_seconds = get_remaining_hold_seconds(reg)

    return render_template(
        "registrations/detail.html",
        reg=reg,
        history_items=history_items,
        available_actions=available_actions,
        remaining_hold_seconds=remaining_hold_seconds,
    )


@registrations_bp.route("/registrations/<int:reg_id>/transition", methods=["POST"])
@login_required
def transition_registration_route(reg_id):
    new_status = request.form.get("new_status", "").strip()
    note = request.form.get("note", "")
    next_url = request.form.get("next", "").strip()

    try:
        transition_registration_status(
            registration_id=reg_id,
            new_status=new_status,
            actor=current_user,
            note=note,
        )
        flash(f"Registration updated to '{new_status.replace('_', ' ')}'.", "success")
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)
    except (ValidationError, ConflictError) as exc:
        flash(str(exc), "danger")

    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        parts = urlsplit(next_url)
        if not parts.scheme and not parts.netloc:
            return redirect(next_url)
    return redirect(url_for("registrations.registration_detail", reg_id=reg_id))


@registrations_bp.route("/registrations/<int:reg_id>/notes", methods=["POST"])
@login_required
def add_note_route(reg_id):
    note = request.form.get("note", "")
    try:
        add_registration_note(reg_id, note, current_user)
        flash("Note added to registration timeline.", "success")
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)
    except ValidationError as exc:
        flash(str(exc), "danger")

    return redirect(url_for("registrations.registration_detail", reg_id=reg_id))
