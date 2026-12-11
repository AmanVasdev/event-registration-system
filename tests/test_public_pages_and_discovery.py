from datetime import datetime, timedelta, timezone

import pytest

from config import _normalize_database_url
from app.extensions import db
from app.models import Event, Registration, RegistrationHistory, Session
from app.models.registration_history import ImmutableHistoryError
from tests.conftest import login_as


def _future_window():
    now = datetime.now(timezone.utc)
    return now + timedelta(days=1), now + timedelta(days=3)


def _make_event(created_by, title="Discovery Event", category="Conference", archived=False):
    start, end = _future_window()
    event = Event(
        title=title,
        description="An event used by the public discovery tests.",
        venue="Riverside Hall",
        category=category,
        start_date=start,
        end_date=end,
        is_archived=archived,
        created_by=created_by,
    )
    db.session.add(event)
    db.session.commit()
    return event


def _make_session(event, title="Opening Session", capacity=20):
    start, end = _future_window()
    session_obj = Session(
        event_id=event.id,
        title=title,
        location="Main Hall",
        start_time=start + timedelta(hours=1),
        end_time=start + timedelta(hours=3),
        capacity=capacity,
    )
    db.session.add(session_obj)
    db.session.commit()
    return session_obj


def test_public_landing_calendar_and_event_detail_render(client, organizer_user):
    event = _make_event(organizer_user.id, title="Public Render Event", category="Workshop")
    session_obj = _make_session(event, title="Hands-on Lab")

    home = client.get("/")
    assert home.status_code == 200
    assert b"Where good people" in home.data
    assert b"Public Render Event" in home.data

    calendar = client.get("/public/events")
    assert calendar.status_code == 200
    assert b"Public Render Event" in calendar.data

    detail = client.get(f"/public/events/{event.id}")
    assert detail.status_code == 200
    assert b"Public Render Event" in detail.data
    assert b"Hands-on Lab" in detail.data

    register = client.get(f"/public/sessions/{session_obj.id}/register")
    assert register.status_code == 200
    assert b"Reserve my seat" in register.data

    # Archived events disappear from the public site entirely.
    event.is_archived = True
    db.session.commit()
    assert client.get(f"/public/events/{event.id}").status_code == 404
    archived_calendar = client.get("/public/events")
    assert b"Public Render Event" not in archived_calendar.data


def test_public_search_and_category_filter(client, organizer_user):
    _make_event(organizer_user.id, title="Robotics Workshop", category="Workshop")
    _make_event(organizer_user.id, title="Cloud Conference", category="Conference")

    search = client.get("/?q=Robotics")
    assert search.status_code == 200
    assert b"Robotics Workshop" in search.data
    assert b"Cloud Conference" not in search.data

    filtered = client.get("/?category=Workshop")
    assert filtered.status_code == 200
    assert b"Robotics Workshop" in filtered.data
    assert b"Cloud Conference" not in filtered.data


def test_event_category_cover_validation_and_persistence(client, organizer_user):
    login_as(client, organizer_user.email)
    start, end = _future_window()
    start_raw = start.strftime("%Y-%m-%dT%H:%M")
    end_raw = end.strftime("%Y-%m-%dT%H:%M")

    ok = client.post(
        "/events/create",
        data={
            "title": "Design Systems Summit",
            "description": "A day about interfaces.",
            "venue": "Studio 5",
            "category": "Seminar",
            "cover_image_url": "https://images.example.com/cover.jpg",
            "start_date": start_raw,
            "end_date": end_raw,
        },
        follow_redirects=False,
    )
    assert ok.status_code == 302
    created = Event.query.filter_by(title="Design Systems Summit").first()
    assert created is not None
    assert created.category == "Seminar"
    assert created.cover_image_url == "https://images.example.com/cover.jpg"

    bad_category = client.post(
        "/events/create",
        data={
            "title": "Bad Category",
            "venue": "Studio 5",
            "category": "Banquet",
            "start_date": start_raw,
            "end_date": end_raw,
        },
    )
    assert bad_category.status_code == 200
    assert b"valid event category" in bad_category.data

    bad_cover = client.post(
        "/events/create",
        data={
            "title": "Bad Cover",
            "venue": "Studio 5",
            "category": "Meetup",
            "cover_image_url": "javascript:alert(1)",
            "start_date": start_raw,
            "end_date": end_raw,
        },
    )
    assert bad_cover.status_code == 200
    assert b"valid http(s) address" in bad_cover.data


def test_csv_export_escapes_spreadsheet_formulas(client, organizer_user, sample_event):
    session_obj = _make_session(sample_event, title="Formula Session", capacity=10)
    dangerous_name = '=HYPERLINK("https://example.com","click")'
    db.session.add(
        Registration(
            session_id=session_obj.id,
            attendee_name=dangerous_name,
            attendee_email="formula@example.com",
            status="confirmed",
        )
    )
    db.session.add(
        Registration(
            session_id=session_obj.id,
            attendee_name="@SUM(1+1)",
            attendee_email="sum@example.com",
            status="reserved",
        )
    )
    db.session.commit()

    login_as(client, organizer_user.email)
    response = client.get(f"/sessions/{session_obj.id}/export-csv")
    assert response.status_code == 200

    body = response.data.decode("utf-8")
    assert "'=HYPERLINK" in body
    assert "'@SUM" in body
    assert "\n=HYPERLINK" not in body
    assert "\n@SUM" not in body


def test_registration_history_is_immutable(client, organizer_user, sample_event):
    session_obj = _make_session(sample_event, title="Audit Session")
    login_as(client, organizer_user.email)
    client.post(
        f"/public/sessions/{session_obj.id}/register",
        data={"attendee_name": "Audit User", "attendee_email": "audit@example.com"},
    )
    history = RegistrationHistory.query.first()
    assert history is not None

    history.note = "tampered"
    with pytest.raises(ImmutableHistoryError):
        db.session.commit()
    db.session.rollback()

    history = RegistrationHistory.query.first()
    db.session.delete(history)
    with pytest.raises(ImmutableHistoryError):
        db.session.commit()
    db.session.rollback()


def test_database_url_normalization():
    assert (
        _normalize_database_url("postgres://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        _normalize_database_url("postgresql://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        _normalize_database_url("postgresql+psycopg://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert _normalize_database_url("sqlite:///local.db") == "sqlite:///local.db"
    assert _normalize_database_url(None) is None


def test_calendar_download_returns_ics(client, organizer_user):
    event = _make_event(organizer_user.id, title="Calendar Export Event")

    response = client.get(f"/public/events/{event.id}/calendar.ics")
    assert response.status_code == 200
    assert response.mimetype == "text/calendar"
    body = response.data.decode("utf-8")
    assert "BEGIN:VCALENDAR" in body
    assert "SUMMARY:Calendar Export Event" in body
    assert f"event-{event.id}@busy-events" in body
