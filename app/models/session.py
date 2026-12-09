
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint

from app.extensions import db


class Session(db.Model):
    __tablename__ = "sessions"

    id = db.Column(db.Integer, primary_key=True)

    event_id = db.Column(
        db.Integer,
        db.ForeignKey("events.id"),
        nullable=False,
        index=True
    )

    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)

    start_time = db.Column(db.DateTime(timezone=True), nullable=False)
    end_time = db.Column(db.DateTime(timezone=True), nullable=False)

    location = db.Column(db.String(255), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    event = db.relationship("Event", backref="sessions")

    __table_args__ = (
        CheckConstraint(
            "capacity > 0",
            name="check_session_capacity"
        ),
        CheckConstraint(
            "end_time > start_time",
            name="check_session_time"
        ),
    )

    def __repr__(self):
        return f"<Session {self.title}>"
