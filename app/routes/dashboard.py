
from flask import Blueprint, redirect, url_for
from flask_login import login_required, current_user

from app.routes.decorators import role_required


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
    return "<h1>Organizer Dashboard</h1><p>Welcome, Organizer!</p>"


@dashboard.route("/staff")
@role_required("staff")
def staff_dashboard():
    return "<h1>Staff Dashboard</h1><p>Welcome, Check-in Staff!</p>"
