from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Registration, Session, StaffAssignment
from tests.conftest import login_as


def _dt_str(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def test_session_crud_and_validations(client, organizer_user, sample_event):
    login_as(client, organizer_user.email)
    now = datetime.now(timezone.utc)

    # Invalid: end_time <= start_time
    bad_order = client.post(
        f"/events/{sample_event.id}/sessions/create",
        data={
            "title": "Workshop A",
            "location": "Room 1",
            "start_time": _dt_str(now + timedelta(hours=3)),
            "end_time": _dt_str(now + timedelta(hours=1)),
            "capacity": "20",
        },
    )
    assert bad_order.status_code == 200
    assert b"Session end time must be after start time." in bad_order.data

    # Invalid: outside parent event dates
    outside_event = client.post(
        f"/events/{sample_event.id}/sessions/create",
        data={
            "title": "Workshop Out",
            "location": "Room 1",
            "start_time": _dt_str(now + timedelta(days=10)),
            "end_time": _dt_str(now + timedelta(days=10, hours=2)),
            "capacity": "20",
        },
    )
    assert outside_event.status_code == 200
    assert b"must fall within the parent event" in outside_event.data

    # Invalid: zero capacity
    zero_cap = client.post(
        f"/events/{sample_event.id}/sessions/create",
        data={
            "title": "Workshop Zero",
            "location": "Room 1",
            "start_time": _dt_str(now + timedelta(hours=1)),
            "end_time": _dt_str(now + timedelta(hours=2)),
            "capacity": "0",
        },
    )
    assert zero_cap.status_code == 200
    assert b"positive whole number" in zero_cap.data

    # Valid creation
    ok = client.post(
        f"/events/{sample_event.id}/sessions/create",
        data={
            "title": "Keynote",
            "description": "Opening remarks",
            "location": "Main Hall",
            "start_time": _dt_str(now + timedelta(hours=1)),
            "end_time": _dt_str(now + timedelta(hours=3)),
            "capacity": "10",
        },
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert b"Session created successfully!" in ok.data
    s = Session.query.filter_by(title="Keynote").first()
    assert s is not None

    # Edit session
    edit_resp = client.post(
        f"/sessions/{s.id}/edit",
        data={
            "title": "Keynote Updated",
            "description": "Updated",
            "location": "Hall B",
            "start_time": _dt_str(now + timedelta(hours=2)),
            "end_time": _dt_str(now + timedelta(hours=4)),
            "capacity": "15",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert db.session.get(Session, s.id).title == "Keynote Updated"

    # Delete empty session succeeds
    del_resp = client.post(f"/sessions/{s.id}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    assert b"Session deleted successfully." in del_resp.data
    assert db.session.get(Session, s.id) is None


def test_cannot_reduce_capacity_below_occupied_or_delete_with_registrations(
    client, organizer_user, sample_event
):
    now = datetime.now(timezone.utc)
    s = Session(
        event_id=sample_event.id,
        title="Busy Track",
        location="Room 2",
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=3),
        capacity=5,
    )
    db.session.add(s)
    db.session.flush()

    for i in range(3):
        db.session.add(
            Registration(
                session_id=s.id,
                attendee_name=f"Guest {i}",
                attendee_email=f"guest{i}@example.com",
                status="confirmed",
            )
        )
    db.session.commit()

    login_as(client, organizer_user.email)
    resp = client.post(
        f"/sessions/{s.id}/edit",
        data={
            "title": "Busy Track",
            "location": "Room 2",
            "start_time": _dt_str(now + timedelta(hours=1)),
            "end_time": _dt_str(now + timedelta(hours=3)),
            "capacity": "2",
        },
    )
    assert resp.status_code == 200
    assert b"Capacity cannot be less than currently occupied seats (3)." in resp.data
    assert db.session.get(Session, s.id).capacity == 5

    del_resp = client.post(f"/sessions/{s.id}/delete", follow_redirects=True)
    assert b"Cannot delete a session that already has registrations" in del_resp.data
    assert db.session.get(Session, s.id) is not None


def test_staff_assignment_and_server_side_authorization(
    client, organizer_user, staff_user, other_staff_user, sample_event
):
    now = datetime.now(timezone.utc)
    s1 = Session(
        event_id=sample_event.id,
        title="Assigned Session",
        location="Room A",
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=2),
        capacity=10,
    )
    s2 = Session(
        event_id=sample_event.id,
        title="Unassigned Session",
        location="Room B",
        start_time=now + timedelta(hours=3),
        end_time=now + timedelta(hours=4),
        capacity=10,
    )
    db.session.add_all([s1, s2])
    db.session.commit()

    # Organizer assigns staff_user to s1
    login_as(client, organizer_user.email)
    assign_resp = client.post(
        f"/sessions/{s1.id}/staff/assign",
        data={"staff_user_id": str(staff_user.id)},
        follow_redirects=True,
    )
    assert assign_resp.status_code == 200
    assert b"Staff member assigned to session." in assign_resp.data
    assert StaffAssignment.query.filter_by(user_id=staff_user.id, session_id=s1.id).first() is not None

    # Staff can view s1, forbidden on s2, forbidden on create/edit/delete/assign
    client.post("/logout")
    login_as(client, staff_user.email)

    list_resp = client.get("/sessions")
    assert list_resp.status_code == 200
    assert b"Assigned Session" in list_resp.data
    assert b"Unassigned Session" not in list_resp.data

    assert client.get(f"/sessions/{s1.id}").status_code == 200
    assert client.get(f"/sessions/{s2.id}").status_code == 403
    assert client.get(f"/events/{sample_event.id}").status_code == 403
    assert client.get(f"/events/{sample_event.id}/sessions/create").status_code == 403
    assert client.get(f"/sessions/{s1.id}/edit").status_code == 403
    assert client.post(f"/sessions/{s1.id}/delete").status_code == 403
    assert client.post(f"/sessions/{s1.id}/staff/assign", data={"staff_user_id": str(other_staff_user.id)}).status_code == 403
    assert client.post(f"/sessions/{s1.id}/staff/{staff_user.id}/remove").status_code == 403

    # Organizer removes assignment -> staff loses access immediately
    client.post("/logout")
    login_as(client, organizer_user.email)
    rem_resp = client.post(
        f"/sessions/{s1.id}/staff/{staff_user.id}/remove",
        follow_redirects=True,
    )
    assert rem_resp.status_code == 200
    assert b"Staff member removed from session." in rem_resp.data

    client.post("/logout")
    login_as(client, staff_user.email)
    assert client.get(f"/sessions/{s1.id}").status_code == 403
