import logging
import re
import socket
from datetime import datetime

from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from app.constants import EVENT_CATEGORIES
from app.extensions import csrf, db, login_manager, migrate
from app.utils.cover_images import event_cover
from app.utils.datetime_utils import (
    format_date,
    format_date_short,
    format_day,
    format_day_number,
    format_dt,
    format_dt_input,
    format_duration,
    format_month,
    format_time,
)


def _safe_db_error(exc: Exception) -> str:
    """Return a short database error with credentials removed.

    The health endpoint is public, so it must never echo a connection string.
    The full exception still goes to the Render log.
    """
    message = str(exc)
    message = re.sub(
        r"(postgres(?:ql)?(?:\+\w+)?://)[^@\s]+@",
        r"\1***@",
        message,
    )
    message = re.sub(r"(password=)[^\s&]+", r"\1***", message, flags=re.IGNORECASE)
    return message[:1500]


def create_app(test_config=None):
    app = Flask(__name__)

    # Load application configuration
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Check required configuration
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is missing. Set it in the environment (or .env locally)."
        )

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError(
            "DATABASE_URL is missing. Set it in the environment (or .env locally)."
        )

    # Configure logging.  Do not log configuration values: DATABASE_URL and
    # SECRET_KEY must never end up in Render's log stream.
    if not app.testing:
        logging.basicConfig(
            level=getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

    # Render terminates TLS in front of Gunicorn.  ProxyFix makes request.url
    # and request.is_secure reflect the original request.
    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1
        )

    # Initialize extensions
    db.init_app(app)

    # Register database models
    from app import models  # noqa: F401
    from app.models import CapacityAlert, Event, Session, User

    # Configure Flask-Login.  Returning None for a deactivated user also ends
    # any session that was created before the account was deactivated.
    @login_manager.user_loader
    def load_user(user_id):
        try:
            user = db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None
        if user is None or not user.is_active:
            return None
        return user

    migrate.init_app(app, db)
    login_manager.init_app(app)
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "warning"
    csrf.init_app(app)

    # Register Jinja helpers
    app.jinja_env.filters["format_dt"] = format_dt
    app.jinja_env.filters["format_dt_input"] = format_dt_input
    app.jinja_env.filters["format_date"] = format_date
    app.jinja_env.filters["format_date_short"] = format_date_short
    app.jinja_env.filters["format_day"] = format_day
    app.jinja_env.filters["format_day_number"] = format_day_number
    app.jinja_env.filters["format_month"] = format_month
    app.jinja_env.filters["format_time"] = format_time
    app.jinja_env.filters["format_duration"] = format_duration
    app.jinja_env.globals["event_cover"] = event_cover
    app.jinja_env.globals["EVENT_CATEGORIES"] = EVENT_CATEGORIES

    @app.context_processor
    def inject_global_context():
        active_alert_count = 0
        if current_user.is_authenticated and getattr(current_user, "role", None) == "organizer":
            try:
                active_alert_count = (
                    CapacityAlert.query.join(Session, CapacityAlert.session_id == Session.id)
                    .join(Event, Session.event_id == Event.id)
                    .filter(
                        CapacityAlert.resolved_at.is_(None),
                        CapacityAlert.dismissed_at.is_(None),
                        Event.is_archived.is_(False),
                    )
                    .count()
                )
            except SQLAlchemyError:
                app.logger.exception("Failed to query active capacity alert count.")
                active_alert_count = 0
        return {
            "active_alert_count": active_alert_count,
            "current_year": datetime.now().year,
        }

    # Register blueprints
    from app.routes.public import public_bp, home as public_home
    app.register_blueprint(public_bp)
    app.add_url_rule("/", endpoint="home", view_func=public_home)

    from app.routes.auth import auth
    app.register_blueprint(auth)

    from app.routes.dashboard import dashboard
    app.register_blueprint(dashboard)

    from app.routes.organizer import organizer
    app.register_blueprint(organizer)

    from app.routes.events import events
    app.register_blueprint(events)

    from app.routes.sessions import sessions_bp
    app.register_blueprint(sessions_bp)

    from app.routes.registrations import registrations_bp
    app.register_blueprint(registrations_bp)

    from app.routes.alerts import alerts_bp
    app.register_blueprint(alerts_bp)

    # CLI command for scheduled/manual reservation expiry
    @app.cli.command("expire-reservations")
    def expire_reservations_command():
        """Expire overdue reserved registrations and free seats."""
        from app.services.registration_service import expire_stale_reservations

        count = expire_stale_reservations(commit=True)
        print(f"Expired {count} reservation(s).")

    # Health checks.  /health is deliberately dependency-free so it can be
    # used as a fast liveness probe.  /health/db checks the database and the
    # migration revision, which is helpful when diagnosing a Render deploy.
    @app.get("/health")
    def health():
        return jsonify({
            "status": "success",
            "message": "Event Registration System is running!",
        })

    @app.get("/health/net")
    def health_net():
        """Diagnose outbound TCP reachability to the configured database host.

        This endpoint never returns the connection string or credentials.  It
        exists because a Render instance can be healthy while its network cannot
        reach the Neon endpoint, which looks like a generic 500 to users.
        """
        try:
            url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
        except Exception as exc:  # malformed URL is a configuration error
            return jsonify({
                "status": "error",
                "stage": "parse",
                "error_type": type(exc).__name__,
            }), 503

        host = url.host
        port = url.port or 5432
        if not host:
            return jsonify({
                "status": "error",
                "stage": "host",
                "message": "Database URL has no host.",
            }), 503

        try:
            addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            return jsonify({
                "status": "error",
                "stage": "dns",
                "host": host,
                "port": port,
                "error_type": type(exc).__name__,
                "error": _safe_db_error(exc),
            }), 503

        results = []
        seen = set()
        for family, socktype, proto, _canonname, sockaddr in addresses:
            key = (family, sockaddr)
            if key in seen:
                continue
            seen.add(key)
            entry = {
                "family": "IPv6" if family == socket.AF_INET6 else "IPv4",
                "address": sockaddr[0],
                "port": sockaddr[1],
            }
            try:
                sock = socket.socket(family, socktype, proto)
                sock.settimeout(5)
                try:
                    sock.connect(sockaddr)
                    entry["ok"] = True
                finally:
                    sock.close()
            except OSError as exc:
                entry["ok"] = False
                entry["error_type"] = type(exc).__name__
                entry["error"] = _safe_db_error(exc)
            results.append(entry)

        return jsonify({
            "status": "success" if any(item.get("ok") for item in results) else "error",
            "host": host,
            "port": port,
            "addresses": results,
        }), 200 if any(item.get("ok") for item in results) else 503

    @app.get("/health/db")
    def health_db():
        # Keep the public response free of connection strings and credentials.
        # The full exception is written to the Render log for diagnosis.
        try:
            db.session.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            app.logger.error("Database connection check failed: %s", exc)
            return jsonify({
                "status": "error",
                "database": "unreachable",
                "stage": "connect",
                "error_type": type(exc).__name__,
                "error": _safe_db_error(exc),
            }), 503

        try:
            revision = db.session.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
        except SQLAlchemyError as exc:
            app.logger.error("Migration revision query failed: %s", exc)
            return jsonify({
                "status": "error",
                "database": "ok",
                "stage": "migration",
                "error_type": type(exc).__name__,
                "error": _safe_db_error(exc),
            }), 503

        return jsonify({
            "status": "success",
            "database": "ok",
            "migration_revision": revision,
        })

    # Error handlers
    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return render_template(
            "errors/400.html",
            message="Your form session expired. Please go back, refresh the page and try again.",
        ), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(error):
        return render_template(
            "errors/400.html",
            message="That file is too large. The upload limit is 2 MB.",
        ), 413

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.error(
            "Unhandled 500 error: %s", error,
            exc_info=(type(error), error, error.__traceback__),
        )
        return render_template("errors/500.html"), 500

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if request.is_secure:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    return app
