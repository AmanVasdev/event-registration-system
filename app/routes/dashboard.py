from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.routes.decorators import role_required
from app.services.dashboard_service import get_dashboard_data

dashboard = Blueprint("dashboard", __name__)


@dashboard.route("/dashboard")
@login_required
def index():
    if current_user.role == "organizer":
        return redirect(url_for("dashboard.organizer_dashboard"))

    if current_user.role == "staff":
        return redirect(url_for("dashboard.staff_dashboard"))

    return redirect(url_for("auth.login"))


@dashboard.route("/organizer")
@role_required("organizer")
def organizer_dashboard():
    data = get_dashboard_data(current_user)
    return render_template("dashboard/organizer.html", data=data)


@dashboard.route("/staff")
@role_required("staff")
def staff_dashboard():
    data = get_dashboard_data(current_user)
    return render_template("dashboard/staff.html", data=data)
