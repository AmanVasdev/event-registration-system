from datetime import datetime, timezone

from sqlalchemy import event

from app.extensions import db


class ImmutableHistoryError(RuntimeError):
    """Raised when application code tries to rewrite the audit trail."""


class RegistrationHistory(db.Model):
    __tablename__ = "registration_history"

    id = db.Column(db.Integer, primary_key=True)

    registration_id = db.Column(
        db.Integer,
        db.ForeignKey("registrations.id"),
        nullable=False,
        index=True
    )

    old_status = db.Column(db.String(20), nullable=True)
    new_status = db.Column(db.String(20), nullable=False)

    changed_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=True
    )

    note = db.Column(db.Text, nullable=True)

    changed_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    registration = db.relationship(
        "Registration",
        backref="history"
    )

    actor = db.relationship(
        "User",
        backref="registration_changes"
    )

    def __repr__(self):
        return f"<RegistrationHistory {self.registration_id}>"


@event.listens_for(RegistrationHistory, "before_update")
def _reject_history_update(mapper, connection, target):
    raise ImmutableHistoryError(
        "Registration history is append-only and cannot be edited."
    )


@event.listens_for(RegistrationHistory, "before_delete")
def _reject_history_delete(mapper, connection, target):
    raise ImmutableHistoryError(
        "Registration history is append-only and cannot be deleted."
    )
