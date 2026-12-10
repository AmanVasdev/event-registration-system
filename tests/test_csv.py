from datetime import datetime, timedelta, timezone
import io

from app.extensions import db
from app.models import Registration, Session, StaffAssignment
from tests.conftest import login_as


def _make_session(event, title="CSV Session", capacity=2):
    now = datetime.now(timezone.utc)
    s = Session(
        event_id=event.id,
        title=title,
        location="Room C",
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=3),
        capacity=capacity,
    )
    db.session.add(s)
    db.session.commit()
    return s


def test_csv_import_partial_success_duplicates_and_capacity(
    client, organizer_user, staff_user, sample_event
):
    s = _make_session(sample_event, capacity=2)
    db.session.add(
        Registration(
            session_id=s.id,
            attendee_name="Existing User",
            attendee_email="existing@example.com",
            status="confirmed",
        )
    )
    db.session.commit()

    # Staff cannot import CSV
    login_as(client, staff_user.email)
    assert client.get(f"/sessions/{s.id}/import-csv").status_code == 403

    # Organizer imports mixed CSV:
    # - row 2: existing@example.com -> duplicate
    # - row 3: missing name -> rejected
    # - row 4: bad-email -> rejected
    # - row 5: valid new@example.com -> created (fills 2/2 capacity)
    # - row 6: valid overflow@example.com -> rejected (full capacity)
    client.post("/logout")
    login_as(client, organizer_user.email)

    csv_payload = (
        "attendee_name,attendee_email\n"
        "Existing Duplicate,existing@example.com\n"
        ",missingname@example.com\n"
        "Bad Email,not-an-email\n"
        "Valid New,new@example.com\n"
        "Overflow Guest,overflow@example.com\n"
    )
    resp = client.post(
        f"/sessions/{s.id}/import-csv",
        data={"csv_file": (io.BytesIO(csv_payload.encode("utf-8")), "attendees.csv")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"1 created, 1 duplicate, 3 rejected." in resp.data
    assert Registration.query.filter_by(session_id=s.id, attendee_email="new@example.com").first() is not None
    assert Registration.query.filter_by(session_id=s.id, attendee_email="overflow@example.com").first() is None


def test_csv_export_permissions_and_contents(
    client, organizer_user, staff_user, other_staff_user, sample_event
):
    s = _make_session(sample_event, capacity=5)
    db.session.add(StaffAssignment(user_id=staff_user.id, session_id=s.id, assigned_by=organizer_user.id))
    db.session.add(
        Registration(
            session_id=s.id,
            attendee_name="Jane Doe",
            attendee_email="jane@example.com",
            status="checked_in",
        )
    )
    db.session.commit()

    # Unassigned staff gets 403
    login_as(client, other_staff_user.email)
    assert client.get(f"/sessions/{s.id}/export-csv").status_code == 403

    # Assigned staff can export
    client.post("/logout")
    login_as(client, staff_user.email)
    resp = client.get(f"/sessions/{s.id}/export-csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.content_type
    assert f"checkin-session-{s.id}.csv" in resp.headers["Content-Disposition"]
    body = resp.data.decode("utf-8")
    assert "Attendee Name,Attendee Email,Status" in body
    assert "Jane Doe,jane@example.com,checked_in" in body
