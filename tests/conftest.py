from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy.engine import Engine
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db as _db
from app.models import Event, User


@sa_event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    # Enforce foreign keys in SQLite so tests match PostgreSQL referential checks.
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


@pytest.fixture()
def app(tmp_path):
    db_path = tmp_path / "test_event_reg.db"
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}?check_same_thread=False",
            "WTF_CSRF_ENABLED": False,
            "RESERVATION_HOLD_MINUTES": 15,
            "APP_TIMEZONE": "UTC",
        }
    )

    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture()
def csrf_app(tmp_path):
    db_path = tmp_path / "test_csrf.db"
    application = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret-key",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}?check_same_thread=False",
            "WTF_CSRF_ENABLED": True,
            "RESERVATION_HOLD_MINUTES": 15,
            "APP_TIMEZONE": "UTC",
        }
    )

    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()
        _db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    return _db


@pytest.fixture()
def organizer_user(app):
    user = User(
        name="Org User",
        email="organizer@example.com",
        password_hash=generate_password_hash("StrongPassword123!"),
        role="organizer",
        is_active=True,
    )
    _db.session.add(user)
    _db.session.commit()
    return user


@pytest.fixture()
def staff_user(app):
    user = User(
        name="Staff User",
        email="staff@example.com",
        password_hash=generate_password_hash("StrongPassword123!"),
        role="staff",
        is_active=True,
    )
    _db.session.add(user)
    _db.session.commit()
    return user


@pytest.fixture()
def other_staff_user(app):
    user = User(
        name="Other Staff",
        email="staff2@example.com",
        password_hash=generate_password_hash("StrongPassword123!"),
        role="staff",
        is_active=True,
    )
    _db.session.add(user)
    _db.session.commit()
    return user


@pytest.fixture()
def sample_event(app, organizer_user):
    now = datetime.now(timezone.utc)
    ev = Event(
        title="Annual Tech Conf",
        description="A multi-day conference.",
        venue="Main Convention Center",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=5),
        created_by=organizer_user.id,
    )
    _db.session.add(ev)
    _db.session.commit()
    return ev


def login_as(client, email, password="StrongPassword123!"):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=True,
    )
