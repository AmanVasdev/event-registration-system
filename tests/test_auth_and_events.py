from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import Event, User
from tests.conftest import login_as


def test_health_and_error_pages(client, staff_user):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "success"

    not_found = client.get("/does-not-exist-xyz")
    assert not_found.status_code == 404
    assert b"Page Not Found" in not_found.data

    login_as(client, staff_user.email)
    forbidden = client.get("/events")
    assert forbidden.status_code == 403
    assert b"Access Forbidden" in forbidden.data

    home = client.get("/", follow_redirects=False)
    assert home.status_code == 302
    assert "/dashboard" in home.location


def test_login_and_role_redirects(client, organizer_user, staff_user):
    resp = client.post(
        "/login",
        data={"email": organizer_user.email, "password": "StrongPassword123!"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/dashboard" in resp.location

    resp2 = client.get("/organizer")
    assert resp2.status_code == 200

    # Staff cannot access organizer routes
    client.post("/logout")
    login_as(client, staff_user.email)
    resp3 = client.get("/organizer")
    assert resp3.status_code == 403
    resp4 = client.get("/staff")
    assert resp4.status_code == 200


def test_csrf_enforced_when_enabled(csrf_app):
    c = csrf_app.test_client()
    resp = c.post("/login", data={"email": "a@b.com", "password": "123"})
    assert resp.status_code == 400


def test_organizer_creates_staff_and_staff_cannot(client, organizer_user, staff_user):
    login_as(client, organizer_user.email)
    resp = client.post(
        "/staff/create",
        data={
            "name": "New Staff",
            "email": "newstaff@example.com",
            "password": "VerySecurePassword123!",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert User.query.filter_by(email="newstaff@example.com", role="staff").first() is not None

    client.post("/logout")
    login_as(client, staff_user.email)
    assert client.get("/staff/create").status_code == 403
    assert client.post("/staff/create", data={}).status_code == 403


def test_event_crud_archive_restore_and_validation(client, organizer_user, staff_user):
    login_as(client, organizer_user.email)
    start = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    end = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")

    # Invalid end <= start
    bad = client.post(
        "/events/create",
        data={
            "title": "Bad Event",
            "venue": "Hall A",
            "start_date": end,
            "end_date": start,
        },
    )
    assert bad.status_code == 200
    assert b"End date must be after start date." in bad.data

    # Valid create
    ok = client.post(
        "/events/create",
        data={
            "title": "Dev Summit",
            "description": "Talks",
            "venue": "Hall B",
            "start_date": start,
            "end_date": end,
        },
        follow_redirects=True,
    )
    assert ok.status_code == 200
    ev = Event.query.filter_by(title="Dev Summit").first()
    assert ev is not None

    # Edit
    edit_resp = client.post(
        f"/events/{ev.id}/edit",
        data={
            "title": "Dev Summit Updated",
            "description": "Talks 2",
            "venue": "Hall C",
            "start_date": start,
            "end_date": end,
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert db.session.get(Event, ev.id).title == "Dev Summit Updated"

    # Archive & block edit while archived
    arch = client.post(f"/events/{ev.id}/archive", follow_redirects=True)
    assert arch.status_code == 200
    assert db.session.get(Event, ev.id).is_archived is True

    edit_arch = client.get(f"/events/{ev.id}/edit", follow_redirects=True)
    assert b"Archived events cannot be edited." in edit_arch.data

    # Restore
    rest = client.post(f"/events/{ev.id}/restore", follow_redirects=True)
    assert rest.status_code == 200
    assert db.session.get(Event, ev.id).is_archived is False

    # Staff forbidden on event routes
    client.post("/logout")
    login_as(client, staff_user.email)
    assert client.get("/events").status_code == 403
    assert client.get("/events/create").status_code == 403
    assert client.post(f"/events/{ev.id}/archive").status_code == 403
