from sqlalchemy import text

from app import _safe_db_error
from app.extensions import db
from app.models import User
from tests.conftest import login_as


def test_static_assets_are_served(client):
    css = client.get("/static/css/app.css")
    assert css.status_code == 200
    assert b"--bg:" in css.data

    js = client.get("/static/js/app.js")
    assert js.status_code == 200
    assert b"prefers-reduced-motion" in js.data


def test_safe_db_error_redacts_credentials():
    message = _safe_db_error(
        Exception(
            "could not connect to postgresql://user:secret@db.example.com/app "
            "password=secret"
        )
    )
    assert "secret" not in message
    assert "***" in message
    assert "db.example.com" in message


def test_health_net_reports_missing_host_for_sqlite(client):
    response = client.get("/health/net")
    assert response.status_code == 503
    payload = response.get_json()
    assert payload["stage"] == "host"


def test_health_db_reports_missing_migration_table(client):
    response = client.get("/health/db")
    assert response.status_code == 503
    payload = response.get_json()
    assert payload["database"] == "ok"
    assert payload["stage"] == "migration"
    assert payload["error_type"] == "OperationalError"


def test_health_db_reports_migration_revision(client):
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
    payload = response.get_json()
    assert payload["status"] == "success"
    assert payload["database"] == "ok"
    assert payload["migration_revision"] == "9b1f3c7a2d4e"


def test_invalid_login_does_not_create_a_session(client, organizer_user):
    response = client.post(
        "/login",
        data={"email": organizer_user.email, "password": "definitely-wrong"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Invalid email or password." in response.data

    dashboard = client.get("/dashboard", follow_redirects=False)
    assert dashboard.status_code == 302
    assert "/login" in dashboard.location


def test_deactivated_user_cannot_sign_in(client, staff_user):
    staff_user.is_active = False
    db.session.commit()

    response = client.post(
        "/login",
        data={"email": staff_user.email, "password": "StrongPassword123!"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Invalid email or password." in response.data

    dashboard = client.get("/dashboard", follow_redirects=False)
    assert dashboard.status_code == 302
    assert "/login" in dashboard.location


def test_successful_login_renders_dashboard_without_server_error(client, organizer_user):
    """Regression test for the production login-500 report.

    Login itself only reads the user row.  The 500 appeared on the redirect
    target, where the dashboard queries lifecycle columns and chart data.  This
    test follows the redirect and asserts the whole path renders.
    """
    response = client.post(
        "/login",
        data={"email": organizer_user.email, "password": "StrongPassword123!"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Dashboard" in response.data
    assert b"Registrations by Status" in response.data


def test_anonymous_homepage_is_public(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Where good people" in response.data
    assert b"Browse events" in response.data


def test_authenticated_homepage_redirects_to_dashboard(client, organizer_user):
    login_as(client, organizer_user.email)
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 302
    assert "/dashboard" in response.location
