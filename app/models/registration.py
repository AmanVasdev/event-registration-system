
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, UniqueConstraint

from app.extensions import db


class Registration(db.Model):
    __tablename__ = "registrations"

    id = db.Column(db.Integer, primary_key=True)

    session_id = db.Column(
        db.Integer,
        db.ForeignKey("sessions.id"),
        nullable=False,
        index=True
    )

    attendee_name = db.Column(db.String(120), nullable=False)
    attendee_email = db.Column(db.String(255), nullable=False, index=True)

    status = db.Column(
        db.String(20),
        default="reserved",
        nullable=False
    )

    reserved_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    expires_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    session = db.relationship("Session", backref="registrations")

    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved', 'confirmed', 'checked_in', 'cancelled', 'expired')",
            name="check_registration_status"
        ),
        UniqueConstraint(
            "session_id",
            "attendee_email",
            name="unique_attendee_per_session"
        ),
    )

    def __repr__(self):
        return f"<Registration {self.attendee_email}>"
