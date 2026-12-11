from collections import Counter

from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Event
from app.routes.decorators import role_required
from app.services.capacity_alert_service import get_session_occupied_count
from app.services.csv_service import export_session_checkin_csv, import_registrations_csv
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.services.registration_service import (
    expire_stale_reservations,
    get_session_registrations,
)
from app.services.session_service import (
    create_session,
    delete_session,
    get_session_for_user,
    get_sessions_with_stats,
    update_session,
)
from app.services.staff_assignment_service import (
    assign_staff_to_session,
    list_active_staff,
    list_assignments_for_session,
    unassign_staff_from_session,
)
from app.utils.datetime_utils import parse_form_datetime

sessions_bp = Blueprint("sessions", __name__)


@sessions_bp.route("/sessions")
@login_required
def list_sessions():
    if current_user.role == "organizer":
        event_id_raw = request.args.get("event_id", type=int)
        session_stats = get_sessions_with_stats(event_id=event_id_raw, include_archived=False)
        events = Event.query.filter_by(is_archived=False).order_by(Event.start_date.asc()).all()
        return render_template(
            "sessions/list.html",
            session_stats=session_stats,
            events=events,
            selected_event_id=event_id_raw,
        )

    if current_user.role == "staff":
        session_stats = get_sessions_with_stats(
            staff_user_id=current_user.id,
            include_archived=False,
        )
        return render_template(
            "sessions/list.html",
            session_stats=session_stats,
            events=[],
            selected_event_id=None,
        )

    abort(403)


@sessions_bp.route("/events/<int:event_id>/sessions/create", methods=["GET", "POST"])
@role_required("organizer")
def create_session_route(event_id):
    event = db.get_or_404(Event, event_id)
    if event.is_archived:
        flash("Cannot add sessions to an archived event.", "warning")
        return redirect(url_for("events.event_detail", event_id=event.id))

    if request.method == "POST":
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        location = request.form.get("location", "")
        start_raw = request.form.get("start_time", "")
        end_raw = request.form.get("end_time", "")
        capacity_raw = request.form.get("capacity", "")

        try:
            start_time = parse_form_datetime(start_raw)
            end_time = parse_form_datetime(end_raw)
        except ValueError:
            flash("Please provide valid start and end times.", "danger")
            return render_template("sessions/form.html", event=event, session_obj=None)

        try:
            capacity = int(capacity_raw)
        except (TypeError, ValueError):
            flash("Capacity must be a valid whole number.", "danger")
            return render_template("sessions/form.html", event=event, session_obj=None)

        try:
            session_obj = create_session(
                event_id=event.id,
                title=title,
                description=description,
                location=location,
                start_time=start_time,
                end_time=end_time,
                capacity=capacity,
                actor=current_user,
            )
            flash("Session created successfully!", "success")
            return redirect(url_for("sessions.session_detail", session_id=session_obj.id))
        except (ValidationError, ConflictError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except PermissionDeniedError:
            abort(403)

    return render_template("sessions/form.html", event=event, session_obj=None)


@sessions_bp.route("/sessions/<int:session_id>")
@login_required
def session_detail(session_id):
    try:
        session_obj = get_session_for_user(session_id, current_user)
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)

    expire_stale_reservations(session_id=session_obj.id, commit=True)
    occupied = get_session_occupied_count(session_obj.id)
    assignments = list_assignments_for_session(session_obj.id)
    assigned_user_ids = {a.user_id for a in assignments}
    available_staff = [
        staff for staff in list_active_staff() if staff.id not in assigned_user_ids
    ]
    registrations = get_session_registrations(session_obj.id, current_user)
    status_counts = Counter(reg.status for reg in registrations)

    return render_template(
        "sessions/detail.html",
        session_obj=session_obj,
        occupied=occupied,
        remaining=max(0, session_obj.capacity - occupied),
        assignments=assignments,
        available_staff=available_staff,
        registrations=registrations,
        status_counts=status_counts,
    )


@sessions_bp.route("/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@role_required("organizer")
def edit_session_route(session_id):
    try:
        session_obj = get_session_for_user(session_id, current_user)
    except NotFoundError:
        abort(404)

    if session_obj.event.is_archived:
        flash("Cannot edit sessions of an archived event.", "warning")
        return redirect(url_for("sessions.session_detail", session_id=session_obj.id))

    if request.method == "POST":
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        location = request.form.get("location", "")
        start_raw = request.form.get("start_time", "")
        end_raw = request.form.get("end_time", "")
        capacity_raw = request.form.get("capacity", "")

        try:
            start_time = parse_form_datetime(start_raw)
            end_time = parse_form_datetime(end_raw)
        except ValueError:
            flash("Please provide valid start and end times.", "danger")
            return render_template("sessions/form.html", event=session_obj.event, session_obj=session_obj)

        try:
            capacity = int(capacity_raw)
        except (TypeError, ValueError):
            flash("Capacity must be a valid whole number.", "danger")
            return render_template("sessions/form.html", event=session_obj.event, session_obj=session_obj)

        try:
            update_session(
                session_id=session_obj.id,
                title=title,
                description=description,
                location=location,
                start_time=start_time,
                end_time=end_time,
                capacity=capacity,
                actor=current_user,
            )
            flash("Session updated successfully!", "success")
            return redirect(url_for("sessions.session_detail", session_id=session_obj.id))
        except (ValidationError, ConflictError) as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except PermissionDeniedError:
            abort(403)

    return render_template("sessions/form.html", event=session_obj.event, session_obj=session_obj)


@sessions_bp.route("/sessions/<int:session_id>/delete", methods=["POST"])
@role_required("organizer")
def delete_session_route(session_id):
    try:
        event_id = delete_session(session_id, current_user)
        flash("Session deleted successfully.", "success")
        return redirect(url_for("events.event_detail", event_id=event_id))
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)
    except ConflictError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
        return redirect(url_for("sessions.session_detail", session_id=session_id))


@sessions_bp.route("/sessions/<int:session_id>/staff/assign", methods=["POST"])
@role_required("organizer")
def assign_staff_route(session_id):
    staff_user_id = request.form.get("staff_user_id", type=int)
    if not staff_user_id:
        flash("Please select a staff member to assign.", "danger")
        return redirect(url_for("sessions.session_detail", session_id=session_id))

    try:
        assign_staff_to_session(session_id, staff_user_id, current_user)
        flash("Staff member assigned to session.", "success")
    except NotFoundError as exc:
        flash(str(exc), "danger")
    except PermissionDeniedError:
        abort(403)
    except (ValidationError, ConflictError) as exc:
        db.session.rollback()
        flash(str(exc), "warning")

    return redirect(url_for("sessions.session_detail", session_id=session_id))


@sessions_bp.route("/sessions/<int:session_id>/staff/<int:user_id>/remove", methods=["POST"])
@role_required("organizer")
def remove_staff_route(session_id, user_id):
    try:
        unassign_staff_from_session(session_id, user_id, current_user)
        flash("Staff member removed from session.", "success")
    except NotFoundError:
        flash("Staff assignment was not found.", "warning")
    except PermissionDeniedError:
        abort(403)

    return redirect(url_for("sessions.session_detail", session_id=session_id))


@sessions_bp.route("/sessions/<int:session_id>/import-csv", methods=["GET", "POST"])
@role_required("organizer")
def import_csv_route(session_id):
    try:
        session_obj = get_session_for_user(session_id, current_user)
    except NotFoundError:
        abort(404)

    report = None
    if request.method == "POST":
        file_storage = request.files.get("csv_file")
        try:
            report = import_registrations_csv(session_obj.id, file_storage, current_user)
            c = report["counts"]
            flash(
                f"CSV processed: {c['created']} created, {c['duplicate']} duplicate, {c['rejected']} rejected.",
                "info",
            )
        except NotFoundError:
            abort(404)
        except PermissionDeniedError:
            abort(403)
        except (ValidationError, ConflictError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "sessions/import_csv.html",
        session_obj=session_obj,
        report=report,
    )


@sessions_bp.route("/sessions/<int:session_id>/export-csv")
@login_required
def export_csv_route(session_id):
    try:
        filename, content = export_session_checkin_csv(session_id, current_user)
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)

    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
