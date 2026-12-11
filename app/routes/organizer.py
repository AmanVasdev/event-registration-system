from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, Length

from app.routes.decorators import role_required
from app.services import staff_service
from app.services.exceptions import ServiceError


organizer = Blueprint("organizer", __name__)


class StaffForm(FlaskForm):
    name = StringField(
        "Staff name",
        validators=[DataRequired(), Length(max=120)]
    )

    email = StringField(
        "Staff email",
        validators=[DataRequired(), Email(), Length(max=255)]
    )

    password = PasswordField(
        "Temporary password",
        validators=[DataRequired(), Length(min=12, max=128)]
    )

    submit = SubmitField("Create staff account")


@organizer.route("/staff", methods=["GET"])
@organizer.route("/staff/create", methods=["GET", "POST"])
@role_required("organizer")
def create_staff():
    form = StaffForm()

    if form.validate_on_submit():
        try:
            staff_service.create_staff(
                actor=current_user,
                name=form.name.data,
                email=form.email.data,
                password=form.password.data,
            )
            flash("Staff account created successfully.", "success")
            return redirect(url_for("organizer.create_staff"))
        except ServiceError as exc:
            flash(str(exc), "danger")

    return render_template(
        "organizer/create_staff.html",
        form=form,
        staff_rows=staff_service.list_staff_with_counts(),
    )


@organizer.route("/staff/<int:staff_id>/toggle-active", methods=["POST"])
@role_required("organizer")
def toggle_staff_active(staff_id):
    next_url = request.form.get("next", "").strip()
    try:
        staff = staff_service.list_staff()
        target = next((user for user in staff if user.id == staff_id), None)
        if target is None:
            raise ServiceError("Staff account not found.")
        updated = staff_service.set_staff_active(
            actor=current_user,
            staff_id=staff_id,
            is_active=not target.is_active,
        )
        flash(
            f"{updated.name} is now {'active' if updated.is_active else 'inactive'}.",
            "success",
        )
    except ServiceError as exc:
        flash(str(exc), "danger")

    if next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect(url_for("organizer.create_staff"))
