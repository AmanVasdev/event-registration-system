from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.extensions import db
from app.models import Registration, Session, StaffAssignment
from tests.conftest import login_as


def _seed_session(sample_event, staff_user, organizer_user):
    now = datetime.now(timezone.utc)
    session_obj = Session(
        event_id=sample_event.id,
        title="Smoke Test Session",
        location="Room 1",
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=3),
        capacity=10,
    )
    db.session.add(session_obj)
    db.session.flush()

    registration = Registration(
        session_id=session_obj.id,
        attendee_name="Smoke Attendee",
        attendee_email="smoke@example.com",
        status="confirmed",
        reserved_at=now,
        confirmed_at=now,
    )
    db.session.add(registration)
    db.session.add(
        StaffAssignment(
            user_id=staff_user.id,
            session_id=session_obj.id,
            assigned_by=organizer_user.id,
        )
    )
    db.session.commit()
    return session_obj, registration


def test_organizer_get_routes_render(client, organizer_user, staff_user, sample_event):
    session_obj, registration = _seed_session(sample_event, staff_user, organizer_user)
    login_as(client, organizer_user.email)

    routes = [
        "/dashboard",
        "/organizer",
        "/events",
        "/events?archived=1",
        f"/events/{sample_event.id}",
        f"/events/{sample_event.id}/edit",
        "/events/create",
        "/sessions",
        f"/sessions?event_id={sample_event.id}",
        f"/sessions/{session_obj.id}",
        f"/sessions/{session_obj.id}/edit",
        f"/sessions/{session_obj.id}/import-csv",
        "/registrations",
        "/registrations?q=Smoke&status=confirmed&sort=reserved_asc",
        f"/registrations/{registration.id}",
        "/registrations/create",
        "/alerts",
        "/staff/create",
        "/public/events",
        f"/public/events/{sample_event.id}",
        f"/public/events/{sample_event.id}/calendar.ics",
        f"/public/sessions/{session_obj.id}/register",
        "/health",
    ]

    for route in routes:
        response = client.get(route, follow_redirects=True)
        assert response.status_code == 200, f"{route} returned {response.status_code}"


def test_staff_get_routes_render(client, organizer_user, staff_user, sample_event):
    session_obj, registration = _seed_session(sample_event, staff_user, organizer_user)
    login_as(client, staff_user.email)

    routes = [
        "/dashboard",
        "/staff",
        "/sessions",
        f"/sessions/{session_obj.id}",
        "/registrations",
        f"/registrations/{registration.id}",
        "/registrations/create",
        "/public/events",
        f"/public/events/{sample_event.id}",
        f"/public/sessions/{session_obj.id}/register",
    ]

    for route in routes:
        response = client.get(route, follow_redirects=True)
        assert response.status_code == 200, f"{route} returned {response.status_code}"


def test_anonymous_get_routes_render(client, organizer_user, staff_user, sample_event):
    session_obj, _ = _seed_session(sample_event, staff_user, organizer_user)

    routes = [
        "/",
        "/public/events",
        f"/public/events/{sample_event.id}",
        f"/public/events/{sample_event.id}/calendar.ics",
        f"/public/sessions/{session_obj.id}/register",
        "/login",
        "/health",
    ]

    for route in routes:
        response = client.get(route, follow_redirects=True)
        assert response.status_code == 200, f"{route} returned {response.status_code}"


def test_health_db_route_renders(client):
    db.session.execute(
        text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    )
    db.session.execute(text("DELETE FROM alembic_version"))
    db.session.execute(
        text("INSERT INTO alembic_version (version_num) VALUES ('9b1f3c7a2d4e')")
    )
    db.session.commit()

    response = client.get("/health/db")
    assert response.status_code == 200
    assert response.get_json()["migration_revision"] == "9b1f3c7a2d4e"
