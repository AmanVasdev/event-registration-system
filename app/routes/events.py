from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.constants import EVENT_CATEGORIES, DEFAULT_EVENT_CATEGORY
from app.routes.decorators import role_required
from app.services import event_service
from app.services.exceptions import ServiceError
from app.services.session_service import get_sessions_with_stats
from app.utils.datetime_utils import parse_form_datetime

events = Blueprint("events", __name__)


@events.route("/events")
@role_required("organizer")
def list_events():
    show_archived = request.args.get("archived") == "1"
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()

    event_list = event_service.list_events(
        include_archived=show_archived,
        q=q,
        category=category,
    )

    return render_template(
        "events/list.html",
        events=event_list,
        show_archived=show_archived,
        categories=EVENT_CATEGORIES,
        filters={"q": q, "category": category},
    )


def _read_event_form():
    return {
        "title": request.form.get("title", ""),
        "description": request.form.get("description", ""),
        "venue": request.form.get("venue", ""),
        "category": request.form.get("category", DEFAULT_EVENT_CATEGORY),
        "cover_image_url": request.form.get("cover_image_url", ""),
        "start_date_raw": request.form.get("start_date", ""),
        "end_date_raw": request.form.get("end_date", ""),
    }


def _parse_event_dates(form_data):
    if not form_data["start_date_raw"] or not form_data["end_date_raw"]:
        raise ValueError("Start and end dates are required.")
    return (
        parse_form_datetime(form_data["start_date_raw"]),
        parse_form_datetime(form_data["end_date_raw"]),
    )


@events.route("/events/create", methods=["GET", "POST"])
@role_required("organizer")
def create_event():
    if request.method == "POST":
        form_data = _read_event_form()
        try:
            start_date, end_date = _parse_event_dates(form_data)
            event = event_service.create_event(
                actor=current_user,
                title=form_data["title"],
                description=form_data["description"],
                venue=form_data["venue"],
                start_date=start_date,
                end_date=end_date,
                category=form_data["category"],
                cover_image_url=form_data["cover_image_url"],
            )
            flash("Event created successfully.", "success")
            return redirect(url_for("events.event_detail", event_id=event.id))
        except ValueError:
            flash("Please enter valid start and end dates.", "danger")
        except ServiceError as exc:
            flash(str(exc), "danger")

    return render_template(
        "events/create.html",
        categories=EVENT_CATEGORIES,
        default_category=DEFAULT_EVENT_CATEGORY,
    )


@events.route("/events/<int:event_id>")
@role_required("organizer")
def event_detail(event_id):
    event = event_service.get_event(event_id)
    session_stats = get_sessions_with_stats(event_id=event.id, include_archived=True)
    return render_template(
        "events/detail.html",
        event=event,
        session_stats=session_stats,
    )


@events.route("/events/<int:event_id>/edit", methods=["GET", "POST"])
@role_required("organizer")
def edit_event(event_id):
    event = event_service.get_event(event_id)

    if event.is_archived:
        flash("Archived events cannot be edited.", "warning")
        return redirect(url_for("events.list_events", archived=1))

    if request.method == "POST":
        form_data = _read_event_form()
        try:
            start_date, end_date = _parse_event_dates(form_data)
            event = event_service.update_event(
                actor=current_user,
                event_id=event.id,
                title=form_data["title"],
                description=form_data["description"],
                venue=form_data["venue"],
                start_date=start_date,
                end_date=end_date,
                category=form_data["category"],
                cover_image_url=form_data["cover_image_url"],
            )
            flash("Event updated successfully.", "success")
            return redirect(url_for("events.event_detail", event_id=event.id))
        except ValueError:
            flash("Please enter valid start and end dates.", "danger")
        except ServiceError as exc:
            flash(str(exc), "danger")

    return render_template(
        "events/edit.html",
        event=event,
        categories=EVENT_CATEGORIES,
    )


@events.route("/events/<int:event_id>/archive", methods=["POST"])
@role_required("organizer")
def archive_event(event_id):
    try:
        event = event_service.set_event_archived(
            actor=current_user, event_id=event_id, archived=True
        )
        if event.is_archived:
            flash("Event archived successfully.", "success")
    except ServiceError as exc:
        flash(str(exc), "danger")

    return redirect(url_for("events.list_events"))


@events.route("/events/<int:event_id>/restore", methods=["POST"])
@role_required("organizer")
def restore_event(event_id):
    try:
        event_service.set_event_archived(
            actor=current_user, event_id=event_id, archived=False
        )
        flash("Event restored successfully.", "success")
    except ServiceError as exc:
        flash(str(exc), "danger")

    return redirect(url_for("events.list_events"))
