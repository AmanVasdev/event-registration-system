
from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import login_required
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField
from wtforms.validators import DataRequired, Email, Length
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import User
from app.routes.decorators import role_required


organizer = Blueprint("organizer", __name__)


class StaffForm(FlaskForm):
    name = StringField(
        "Staff Name",
        validators=[DataRequired(), Length(max=120)]
    )

    email = StringField(
        "Staff Email",
        validators=[DataRequired(), Email(), Length(max=255)]
    )

    password = PasswordField(
        "Temporary Password",
        validators=[DataRequired(), Length(min=12)]
    )

    submit = SubmitField("Create Staff Account")


@organizer.route("/staff/create", methods=["GET", "POST"])
@login_required
@role_required("organizer")
def create_staff():
    form = StaffForm()

    if form.validate_on_submit():
        email = form.email.data.strip().lower()

        existing_user = User.query.filter_by(email=email).first()

        if existing_user:
            flash("An account with this email already exists.", "danger")
            staff_members = User.query.filter_by(role="staff").order_by(User.created_at.desc()).all()
            return render_template("organizer/create_staff.html", form=form, staff_members=staff_members)

        staff = User(
            name=form.name.data.strip(),
            email=email,
            password_hash=generate_password_hash(form.password.data),
            role="staff",
            is_active=True
        )

        try:
            db.session.add(staff)
            db.session.commit()
            flash("Staff account created successfully!", "success")
            return redirect(url_for("organizer.create_staff"))

        except Exception:
            db.session.rollback()
            flash("Unable to create staff account. Please try again.", "danger")

    staff_members = User.query.filter_by(role="staff").order_by(User.created_at.desc()).all()
    return render_template("organizer/create_staff.html", form=form, staff_members=staff_members)
