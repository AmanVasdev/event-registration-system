"""Organizer-facing staff account management."""

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import StaffAssignment, User
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)


def _ensure_organizer(actor) -> None:
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can manage staff accounts.")


def _normalize_email(raw_email: str) -> str:
    if not raw_email or not raw_email.strip():
        raise ValidationError("Staff email is required.")
    try:
        info = validate_email(raw_email.strip(), check_deliverability=False)
    except EmailNotValidError as exc:
        raise ValidationError(f"Invalid email address: {exc}") from exc
    clean = info.normalized.lower()
    if len(clean) > 255:
        raise ValidationError("Staff email must be 255 characters or fewer.")
    return clean


def list_staff() -> list[User]:
    return (
        User.query.filter_by(role="staff")
        .order_by(User.is_active.desc(), User.name.asc())
        .all()
    )


def list_staff_with_counts() -> list[dict]:
    rows = (
        db.session.query(StaffAssignment.user_id, func.count(StaffAssignment.id))
        .group_by(StaffAssignment.user_id)
        .all()
    )
    counts = dict(rows)
    return [
        {"user": user, "assignment_count": counts.get(user.id, 0)}
        for user in list_staff()
    ]


def create_staff(*, actor, name: str, email: str, password: str) -> User:
    _ensure_organizer(actor)

    clean_name = (name or "").strip()
    if not clean_name:
        raise ValidationError("Staff name is required.")
    if len(clean_name) > 120:
        raise ValidationError("Staff name must be 120 characters or fewer.")

    clean_email = _normalize_email(email)
    if len(password or "") < 12:
        raise ValidationError("Temporary password must be at least 12 characters.")
    if len(password or "") > 128:
        raise ValidationError("Temporary password must be 128 characters or fewer.")
    if User.query.filter_by(email=clean_email).first() is not None:
        raise ConflictError("An account with this email already exists.")

    staff = User(
        name=clean_name,
        email=clean_email,
        password_hash=generate_password_hash(password),
        role="staff",
        is_active=True,
    )
    try:
        db.session.add(staff)
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ConflictError("An account with this email already exists.") from exc
    return staff


def set_staff_active(*, actor, staff_id: int, is_active: bool) -> User:
    _ensure_organizer(actor)
    staff = db.session.get(User, staff_id)
    if staff is None or staff.role != "staff":
        raise NotFoundError("Staff account not found.")
    staff.is_active = is_active
    db.session.commit()
    return staff
