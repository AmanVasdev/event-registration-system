from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import (
    CapacityAlert,
    Event,
    Registration,
    RegistrationHistory,
    Session,
    StaffAssignment,
)
from tests.conftest import login_as


def _make_session(event, title="Track 1", capacity=2):
    now = datetime.now(timezone.utc)
    s = Session(
        event_id=event.id,
        title=title,
        location="Hall A",
        start_time=now + timedelta(hours=1),
        end_time=now + timedelta(hours=3),
        capacity=capacity,
    )
    db.session.add(s)
    db.session.commit()
    return s


def test_public_registration_capacity_and_overbooking_prevented(client, sample_event):
    s = _make_session(sample_event, capacity=2)

    r1 = client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Alice", "attendee_email": "alice@example.com"},
        follow_redirects=True,
    )
    assert r1.status_code == 200
    assert b"Seat reserved!" in r1.data

    # Duplicate active email rejected
    dup = client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Alice 2", "attendee_email": "ALICE@example.com"},
    )
    assert b"already has an active registration" in dup.data

    # Second attendee fills capacity
    r2 = client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Bob", "attendee_email": "bob@example.com"},
        follow_redirects=True,
    )
    assert b"Seat reserved!" in r2.data

    # Third attendee blocked at full capacity
    r3 = client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Charlie", "attendee_email": "charlie@example.com"},
    )
    assert b"already at full capacity" in r3.data
    assert Registration.query.filter_by(session_id=s.id).count() == 2


def test_concurrent_public_registrations_cannot_overbook(app, sample_event):
    with app.app_context():
        s = _make_session(sample_event, title="Hot Session", capacity=2)
        session_id = s.id

    def attempt(idx):
        with app.test_client() as c:
            resp = c.post(
                f"/public/sessions/{session_id}/register",
                data={
                    "attendee_name": f"User {idx}",
                    "attendee_email": f"user{idx}@example.com",
                },
            )
            return resp.data

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(attempt, range(6)))

    success_count = sum(1 for body in outcomes if b"Seat reserved!" in body)
    assert success_count == 2

    with app.app_context():
        active = Registration.query.filter(
            Registration.session_id == session_id,
            Registration.status.in_(("reserved", "confirmed", "checked_in")),
        ).count()
        assert active == 2


def test_reservation_expiry_frees_seat_and_allows_reregistration(app, client, sample_event):
    s = _make_session(sample_event, capacity=1)
    client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Alice", "attendee_email": "alice@example.com"},
    )
    reg = Registration.query.filter_by(session_id=s.id).first()
    assert reg.status == "reserved"

    # Simulate holding window elapsed
    reg.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.session.commit()

    # Another attendee registers -> stale reservation expires automatically & frees seat
    r2 = client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Bob", "attendee_email": "bob@example.com"},
    )
    assert b"Seat reserved!" in r2.data

    db.session.refresh(reg)
    assert reg.status == "expired"
    assert reg.expired_at is not None

    # CLI command works cleanly too
    runner = app.test_cli_runner()
    res = runner.invoke(args=["expire-reservations"])
    assert res.exit_code == 0
    assert "Expired" in res.output


def test_legal_and_illegal_transitions_and_audit_history(
    client, organizer_user, staff_user, sample_event
):
    s = _make_session(sample_event, capacity=3)
    db.session.add(StaffAssignment(user_id=staff_user.id, session_id=s.id, assigned_by=organizer_user.id))
    db.session.commit()

    # Reserve two attendees
    client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Alice", "attendee_email": "alice@example.com"},
    )
    client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Bob", "attendee_email": "bob@example.com"},
    )
    alice = Registration.query.filter_by(attendee_email="alice@example.com").first()
    bob = Registration.query.filter_by(attendee_email="bob@example.com").first()

    login_as(client, staff_user.email)

    # Illegal: reserved -> checked_in directly
    illegal1 = client.post(
        f"/registrations/{alice.id}/transition",
        data={"new_status": "checked_in"},
        follow_redirects=True,
    )
    assert b"must be confirmed before it can be checked in" in illegal1.data
    db.session.refresh(alice)
    assert alice.status == "reserved"

    # Legal: reserved -> confirmed -> checked_in
    c1 = client.post(
        f"/registrations/{alice.id}/transition",
        data={"new_status": "confirmed", "note": "Verified email"},
        follow_redirects=True,
    )
    assert c1.status_code == 200
    db.session.refresh(alice)
    assert alice.status == "confirmed"
    assert alice.confirmed_at is not None

    c2 = client.post(
        f"/registrations/{alice.id}/transition",
        data={"new_status": "checked_in", "note": "Arrived at desk"},
        follow_redirects=True,
    )
    assert c2.status_code == 200
    db.session.refresh(alice)
    assert alice.status == "checked_in"
    assert alice.checked_in_at is not None

    # Illegal: checked_in -> cancelled
    illegal2 = client.post(
        f"/registrations/{alice.id}/transition",
        data={"new_status": "cancelled"},
        follow_redirects=True,
    )
    assert b"Checked-in registrations cannot be cancelled" in illegal2.data
    db.session.refresh(alice)
    assert alice.status == "checked_in"

    # Legal: reserved -> cancelled on Bob
    canc = client.post(
        f"/registrations/{bob.id}/transition",
        data={"new_status": "cancelled", "note": "Attendee called"},
        follow_redirects=True,
    )
    assert canc.status_code == 200
    db.session.refresh(bob)
    assert bob.status == "cancelled"
    assert bob.cancelled_at is not None

    # Illegal: cancelled -> confirmed
    illegal3 = client.post(
        f"/registrations/{bob.id}/transition",
        data={"new_status": "confirmed"},
        follow_redirects=True,
    )
    assert b"terminal and cannot be changed" in illegal3.data

    # Append-only note
    note_resp = client.post(
        f"/registrations/{alice.id}/notes",
        data={"note": "VIP badge issued"},
        follow_redirects=True,
    )
    assert b"VIP badge issued" in note_resp.data

    # Check audit history timeline
    history = (
        RegistrationHistory.query.filter_by(registration_id=alice.id)
        .order_by(RegistrationHistory.id.asc())
        .all()
    )
    assert len(history) == 4
    assert [(h.old_status, h.new_status, h.changed_by) for h in history] == [
        (None, "reserved", None),
        ("reserved", "confirmed", staff_user.id),
        ("confirmed", "checked_in", staff_user.id),
        ("checked_in", "checked_in", staff_user.id),
    ]
    assert history[1].note == "Verified email"
    assert history[3].note == "VIP badge issued"


def test_capacity_alert_lifecycle_dismiss_and_reappear(
    client, organizer_user, staff_user, sample_event
):
    s = _make_session(sample_event, title="Full Room", capacity=1)

    # Filling capacity creates an active alert
    client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Alice", "attendee_email": "alice@example.com"},
    )
    alert1 = CapacityAlert.query.filter_by(session_id=s.id, resolved_at=None).first()
    assert alert1 is not None
    assert alert1.dismissed_at is None

    # Staff cannot view or dismiss alerts
    login_as(client, staff_user.email)
    assert client.get("/alerts").status_code == 403
    assert client.post(f"/alerts/{alert1.id}/dismiss").status_code == 403

    # Organizer sees alert badge and dismisses alert
    client.post("/logout")
    login_as(client, organizer_user.email)
    alerts_page = client.get("/alerts")
    assert alerts_page.status_code == 200
    assert b"Full Room" in alerts_page.data

    dismiss_resp = client.post(f"/alerts/{alert1.id}/dismiss", follow_redirects=True)
    assert b"Capacity alert dismissed." in dismiss_resp.data
    db.session.refresh(alert1)
    assert alert1.dismissed_at is not None

    # Cancelling registration frees seat & resolves alert1
    alice = Registration.query.filter_by(session_id=s.id).first()
    client.post(
        f"/registrations/{alice.id}/transition",
        data={"new_status": "cancelled"},
    )
    db.session.refresh(alert1)
    assert alert1.resolved_at is not None

    # Filling back to capacity triggers a brand-new active alert!
    client.post("/logout")
    client.post(
        f"/public/sessions/{s.id}/register",
        data={"attendee_name": "Bob", "attendee_email": "bob@example.com"},
    )
    active_alerts = CapacityAlert.query.filter_by(
        session_id=s.id, resolved_at=None, dismissed_at=None
    ).all()
    assert len(active_alerts) == 1
    assert active_alerts[0].id != alert1.id


def test_registration_search_filter_sort_pagination_and_staff_scoping(
    client, organizer_user, staff_user, sample_event
):
    now = datetime.now(timezone.utc)
    ev2 = Event(
        title="Second Event",
        venue="Venue 2",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=4),
        created_by=organizer_user.id,
    )
    db.session.add(ev2)
    db.session.commit()

    s1 = _make_session(sample_event, title="Alpha Session", capacity=50)
    s2 = _make_session(ev2, title="Beta Session", capacity=50)
    db.session.add(StaffAssignment(user_id=staff_user.id, session_id=s1.id, assigned_by=organizer_user.id))
    db.session.commit()

    # Create 25 registrations in s1 and 2 in s2
    for i in range(25):
        db.session.add(
            Registration(
                session_id=s1.id,
                attendee_name=f"Attendee {i:02d}",
                attendee_email=f"person{i:02d}@example.com",
                status="confirmed" if i % 2 == 0 else "reserved",
                reserved_at=now - timedelta(minutes=30 - i),
            )
        )
    db.session.add(
        Registration(
            session_id=s2.id,
            attendee_name="Secret Guest",
            attendee_email="secret@example.com",
            status="reserved",
        )
    )
    db.session.commit()

    login_as(client, organizer_user.email)
    # Pagination page 1 & page 2
    p1 = client.get("/registrations?per_page=10&page=1")
    assert p1.status_code == 200
    assert b"Showing 26 matching registration(s)" in p1.data

    p3 = client.get("/registrations?per_page=10&page=3")
    assert p3.status_code == 200
    assert b"Page 3 of 3" in p3.data

    # Search + filter + sort
    filt = client.get(f"/registrations?q=person04&event_id={sample_event.id}&status=confirmed&sort=reserved_asc")
    assert b"Showing 1 matching registration(s)" in filt.data
    assert b"Attendee 04" in filt.data

    # Staff only sees s1 registrations and cannot view/transition s2 registration
    client.post("/logout")
    login_as(client, staff_user.email)
    staff_list = client.get("/registrations")
    assert b"Showing 25 matching registration(s)" in staff_list.data
    assert b"Secret Guest" not in staff_list.data

    secret_reg = Registration.query.filter_by(attendee_email="secret@example.com").first()
    assert client.get(f"/registrations/{secret_reg.id}").status_code == 403
    assert client.post(f"/registrations/{secret_reg.id}/transition", data={"new_status": "confirmed"}).status_code == 403
