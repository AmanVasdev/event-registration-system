from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from app.routes.decorators import role_required
from app.services.capacity_alert_service import (
    dismiss_capacity_alert,
    list_alerts_for_organizer,
)
from app.services.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.services.registration_service import expire_stale_reservations

alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.route("/alerts")
@role_required("organizer")
def list_alerts():
    expire_stale_reservations(commit=True)
    grouped = list_alerts_for_organizer()
    return render_template("alerts/list.html", **grouped)


@alerts_bp.route("/alerts/<int:alert_id>/dismiss", methods=["POST"])
@role_required("organizer")
def dismiss_alert_route(alert_id):
    try:
        dismiss_capacity_alert(alert_id, current_user)
        flash("Capacity alert dismissed.", "success")
    except NotFoundError:
        abort(404)
    except PermissionDeniedError:
        abort(403)
    except ValidationError as exc:
        flash(str(exc), "info")

    return redirect(url_for("alerts.list_alerts"))
