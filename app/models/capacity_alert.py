
from datetime import datetime, timezone

from sqlalchemy import Index

from app.extensions import db


class CapacityAlert(db.Model):
    __tablename__ = "capacity_alerts"

    id = db.Column(db.Integer, primary_key=True)

    session_id = db.Column(
        db.Integer,
        db.ForeignKey("sessions.id"),
        nullable=False,
        index=True
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    dismissed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    resolved_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True
    )

    session = db.relationship(
        "Session",
        backref="capacity_alerts"
    )

    __table_args__ = (
        Index(
            "unique_unresolved_capacity_alert",
            "session_id",
            unique=True,
            postgresql_where=(resolved_at.is_(None)),
            sqlite_where=(resolved_at.is_(None)),
        ),
    )

    def __repr__(self):
        return f"<CapacityAlert {self.session_id}>"
