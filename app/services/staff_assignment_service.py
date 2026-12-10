from app.extensions import db
from app.models import Session, StaffAssignment, User
from app.services.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)


def list_active_staff() -> list[User]:
    """Return all active staff accounts ordered by name."""
    return (
        User.query.filter_by(role="staff", is_active=True)
        .order_by(User.name.asc())
        .all()
    )


def user_can_access_session(user, session_id: int) -> bool:
    """Return True if user is an organizer or assigned staff for the session."""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if user.role == "organizer":
        return True
    if user.role == "staff":
        session_obj = db.session.get(Session, session_id)
        if session_obj is None or session_obj.event.is_archived:
            return False
        return (
            StaffAssignment.query.filter_by(user_id=user.id, session_id=session_id).first()
            is not None
        )
    return False


def assign_staff_to_session(session_id: int, staff_user_id: int, actor) -> StaffAssignment:
    """Assign an active staff user to a session (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can assign staff to sessions.")

    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")
    if session_obj.event.is_archived:
        raise ConflictError("Cannot modify staff assignments for an archived event.")

    staff_user = db.session.get(User, staff_user_id)
    if staff_user is None or not staff_user.is_active:
        raise NotFoundError("Active staff user not found.")
    if staff_user.role != "staff":
        raise ValidationError("Only users with the staff role can be assigned to sessions.")

    existing = StaffAssignment.query.filter_by(
        user_id=staff_user.id,
        session_id=session_obj.id,
    ).first()
    if existing is not None:
        raise ConflictError(f"{staff_user.name} is already assigned to this session.")

    assignment = StaffAssignment(
        user_id=staff_user.id,
        session_id=session_obj.id,
        assigned_by=actor.id,
    )
    db.session.add(assignment)
    db.session.commit()
    return assignment


def unassign_staff_from_session(session_id: int, staff_user_id: int, actor) -> None:
    """Remove a staff member from a session (organizer only)."""
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can remove staff assignments.")

    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")

    assignment = StaffAssignment.query.filter_by(
        user_id=staff_user_id,
        session_id=session_id,
    ).first()
    if assignment is None:
        raise NotFoundError("Staff assignment not found.")

    db.session.delete(assignment)
    db.session.commit()


def list_assignments_for_session(session_id: int) -> list[StaffAssignment]:
    """Return all staff assignments for a session."""
    return (
        StaffAssignment.query.join(User, StaffAssignment.user_id == User.id)
        .filter(StaffAssignment.session_id == session_id)
        .order_by(User.name.asc())
        .all()
    )
