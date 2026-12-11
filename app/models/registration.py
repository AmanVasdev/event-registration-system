from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index, text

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
    confirmed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    checked_in_at = db.Column(db.DateTime(timezone=True), nullable=True)
    cancelled_at = db.Column(db.DateTime(timezone=True), nullable=True)
    expired_at = db.Column(db.DateTime(timezone=True), nullable=True)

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
        Index(
            "unique_active_attendee_per_session",
            "session_id",
            "attendee_email",
            unique=True,
            postgresql_where=text("status IN ('reserved', 'confirmed', 'checked_in')"),
            sqlite_where=text("status IN ('reserved', 'confirmed', 'checked_in')"),
        ),
        Index("ix_registrations_session_status", "session_id", "status"),
        Index(
            "ix_registrations_expires_reserved",
            "expires_at",
            postgresql_where=text("status = 'reserved'"),
            sqlite_where=text("status = 'reserved'"),
        ),
        Index("ix_registrations_checked_in_at", "checked_in_at"),
    )

    def __repr__(self):
        return f"<Registration {self.attendee_email}>"
