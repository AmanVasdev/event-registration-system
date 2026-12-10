from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Registration, Session, StaffAssignment
from app.services.dashboard_service import get_dashboard_data
from tests.conftest import login_as


def test_organizer_and_staff_dashboards_metrics_and_charts(
    client, organizer_user, staff_user, other_staff_user, sample_event
):
    now = datetime.now(timezone.utc)

    # Session happening today (full)
    s_today = Session(
        event_id=sample_event.id,
        title="Today Keynote",
        location="Main Hall",
        start_time=now - timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        capacity=2,
    )
    # Session tomorrow (not today, not full)
    s_future = Session(
        event_id=sample_event.id,
        title="Tomorrow Workshop",
        location="Room 2",
        start_time=now + timedelta(days=1, hours=1),
        end_time=now + timedelta(days=1, hours=3),
        capacity=10,
    )
    db.session.add_all([s_today, s_future])
    db.session.flush()

    db.session.add(StaffAssignment(user_id=staff_user.id, session_id=s_today.id, assigned_by=organizer_user.id))

    # Registrations in s_today: 1 checked in today, 1 checked in 3 days ago, 1 expired earlier this week
    db.session.add_all(
        [
            Registration(
                session_id=s_today.id,
                attendee_name="Today Walkin",
                attendee_email="walkin@example.com",
                status="checked_in",
                reserved_at=now - timedelta(hours=2),
                checked_in_at=now,
            ),
            Registration(
                session_id=s_today.id,
                attendee_name="Past Checkin",
                attendee_email="past@example.com",
                status="checked_in",
                reserved_at=now - timedelta(days=3, hours=1),
                checked_in_at=now - timedelta(days=3),
            ),
            Registration(
                session_id=s_today.id,
                attendee_name="Expired Guest",
                attendee_email="expired@example.com",
                status="expired",
                reserved_at=now - timedelta(hours=4),
                expired_at=now,
            ),
            Registration(
                session_id=s_future.id,
                attendee_name="Future Confirmed",
                attendee_email="future@example.com",
                status="confirmed",
                reserved_at=now - timedelta(hours=1),
                confirmed_at=now,
            ),
        ]
    )
    db.session.commit()

    # Check organizer dashboard service data
    org_data = get_dashboard_data(organizer_user)
    assert org_data["kpis"]["sessions_today"] == 1
    assert org_data["kpis"]["checkins_today"] == 1
    assert org_data["kpis"]["expired_this_week"] == 1
    assert org_data["kpis"]["sessions_at_capacity"] == 1
    assert len(org_data["charts"]["checkins_14d"]["labels"]) == 14
    assert sum(org_data["charts"]["checkins_14d"]["values"]) == 2
    assert org_data["charts"]["checkins_14d"]["values"][-1] == 1  # today

    # HTTP checks for organizer
    login_as(client, organizer_user.email)
    resp = client.get("/organizer")
    assert resp.status_code == 200
    assert b"Today Keynote" in resp.data
    assert b"Registrations by Status" in resp.data

    # Staff assigned only to s_today
    staff_data = get_dashboard_data(staff_user)
    assert staff_data["kpis"]["total_sessions"] == 1
    assert staff_data["kpis"]["total_registrations"] == 3

    client.post("/logout")
    login_as(client, staff_user.email)
    s_resp = client.get("/staff")
    assert s_resp.status_code == 200
    assert b"Today Keynote" in s_resp.data

    # Unassigned staff sees empty state
    client.post("/logout")
    login_as(client, other_staff_user.email)
    empty_resp = client.get("/staff")
    assert empty_resp.status_code == 200
    assert b"You have no sessions assigned yet." in empty_resp.data
