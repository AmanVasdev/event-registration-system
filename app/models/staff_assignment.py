
from datetime import datetime, timezone

from sqlalchemy import UniqueConstraint

from app.extensions import db


class StaffAssignment(db.Model):
    __tablename__ = "staff_assignments"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    session_id = db.Column(
        db.Integer,
        db.ForeignKey("sessions.id"),
        nullable=False
    )

    assigned_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    assigned_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user = db.relationship("User", foreign_keys=[user_id], backref="staff_assignments")
    assigner = db.relationship("User", foreign_keys=[assigned_by])
    session = db.relationship("Session", backref="staff_assignments")

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "session_id",
            name="unique_staff_session_assignment"
        ),
    )
