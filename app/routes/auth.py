from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email

from werkzeug.security import check_password_hash

from app.models import User


auth = Blueprint("auth", __name__)


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[DataRequired(), Email()]
    )

    password = PasswordField(
        "Password",
        validators=[DataRequired()]
    )

    remember = BooleanField("Keep me signed in")

    submit = SubmitField("Sign in")


def _safe_next_url(target: str | None) -> str | None:
    """Only allow same-site relative redirects (no //evil.example.com)."""
    if not target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return None
    if not parts.path.startswith("/") or parts.path.startswith("//"):
        return None
    return target


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm()

    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()

        if user and user.is_active and check_password_hash(
            user.password_hash, form.password.data
        ):
            # A fresh session on login avoids carrying any anonymous data
            # (including a stale CSRF token) into the authenticated session.
            session.clear()
            login_user(user, remember=form.remember.data)
            flash(f"Welcome back, {user.name}.", "success")

            next_url = _safe_next_url(request.args.get("next"))
            return redirect(next_url or url_for("dashboard.index"))

        flash("Invalid email or password.", "danger")

    return render_template("auth/login.html", form=form)


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))
