from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Event
from app.routes.decorators import role_required
from app.services.session_service import get_sessions_with_stats
from app.utils.datetime_utils import parse_form_datetime

events = Blueprint("events", __name__)


@events.route("/events")
@login_required
@role_required("organizer")
def list_events():
    show_archived = request.args.get("archived") == "1"

    event_list = (
        Event.query.filter_by(is_archived=show_archived)
        .order_by(Event.start_date.asc())
        .all()
    )

    return render_template(
        "events/list.html",
        events=event_list,
        show_archived=show_archived,
    )


@events.route("/events/create", methods=["GET", "POST"])
@login_required
@role_required("organizer")
def create_event():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        venue = request.form.get("venue", "").strip()
        start_date_raw = request.form.get("start_date", "")
        end_date_raw = request.form.get("end_date", "")

        if not title or not venue or not start_date_raw or not end_date_raw:
            flash("Please fill in all required fields.", "danger")
            return render_template("events/create.html")

        try:
            start_date = parse_form_datetime(start_date_raw)
            end_date = parse_form_datetime(end_date_raw)
        except ValueError:
            flash("Please enter valid dates.", "danger")
            return render_template("events/create.html")

        if end_date <= start_date:
            flash("End date must be after start date.", "danger")
            return render_template("events/create.html")

        event = Event(
            title=title,
            description=description or None,
            venue=venue,
            start_date=start_date,
            end_date=end_date,
            created_by=current_user.id,
        )

        try:
            db.session.add(event)
            db.session.commit()
            flash("Event created successfully!", "success")
            return redirect(url_for("events.event_detail", event_id=event.id))
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Failed to create event.")
            flash("Unable to create event. Please try again.", "danger")

    return render_template("events/create.html")


@events.route("/events/<int:event_id>")
@login_required
@role_required("organizer")
def event_detail(event_id):
    event = db.get_or_404(Event, event_id)
    session_stats = get_sessions_with_stats(event_id=event.id, include_archived=True)
    return render_template(
        "events/detail.html",
        event=event,
        session_stats=session_stats,
    )


@events.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("organizer")
def edit_event(event_id):
    event = db.get_or_404(Event, event_id)

    if event.is_archived:
        flash("Archived events cannot be edited.", "warning")
        return redirect(url_for("events.list_events", archived=1))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        venue = request.form.get("venue", "").strip()
        start_date_raw = request.form.get("start_date", "")
        end_date_raw = request.form.get("end_date", "")

        if not title or not venue or not start_date_raw or not end_date_raw:
            flash("Please fill in all required fields.", "danger")
            return render_template("events/edit.html", event=event)

        try:
            start_date = parse_form_datetime(start_date_raw)
            end_date = parse_form_datetime(end_date_raw)
        except ValueError:
            flash("Please enter valid dates.", "danger")
            return render_template("events/edit.html", event=event)

        if end_date <= start_date:
            flash("End date must be after start date.", "danger")
            return render_template("events/edit.html", event=event)

        event.title = title
        event.description = description or None
        event.venue = venue
        event.start_date = start_date
        event.end_date = end_date

        try:
            db.session.commit()
            flash("Event updated successfully!", "success")
            return redirect(url_for("events.event_detail", event_id=event.id))
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Failed to update event %s.", event_id)
            flash("Unable to update event. Please try again.", "danger")

    return render_template("events/edit.html", event=event)


@events.route("/events/<int:event_id>/archive", methods=["POST"])
@login_required
@role_required("organizer")
def archive_event(event_id):
    event = db.get_or_404(Event, event_id)

    if event.is_archived:
        flash("This event is already archived.", "info")
    else:
        event.is_archived = True
        db.session.commit()
        flash("Event archived successfully.", "success")

    return redirect(url_for("events.list_events"))


@events.route("/events/<int:event_id>/restore", methods=["POST"])
@login_required
@role_required("organizer")
def restore_event(event_id):
    event = db.get_or_404(Event, event_id)

    if not event.is_archived:
        flash("This event is not archived.", "info")
    else:
        event.is_archived = False
        db.session.commit()
        flash("Event restored successfully.", "success")

    return redirect(url_for("events.list_events"))
