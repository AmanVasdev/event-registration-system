from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Index

from app.constants import DEFAULT_EVENT_CATEGORY
from app.extensions import db


class Event(db.Model):
    __tablename__ = "events"

    id = db.Column(db.Integer, primary_key=True)

    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    category = db.Column(
        db.String(40),
        nullable=False,
        default=DEFAULT_EVENT_CATEGORY,
        server_default=DEFAULT_EVENT_CATEGORY,
    )
    cover_image_url = db.Column(db.String(500), nullable=True)

    venue = db.Column(db.String(255), nullable=False)

    start_date = db.Column(db.DateTime(timezone=True), nullable=False)
    end_date = db.Column(db.DateTime(timezone=True), nullable=False)

    is_archived = db.Column(db.Boolean, default=False, nullable=False)

    created_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    organizer = db.relationship("User", backref="events")

    __table_args__ = (
        CheckConstraint("end_date > start_date", name="check_event_dates"),
        Index("ix_events_archived_start", "is_archived", "start_date"),
    )

    def __repr__(self):
        return f"<Event {self.title}>"
