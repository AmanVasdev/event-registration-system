import logging

from flask import Flask, jsonify, redirect, render_template, url_for
from flask_login import current_user

from config import Config
from app.extensions import csrf, db, login_manager, migrate
from app.utils.datetime_utils import format_dt, format_dt_input


def create_app(test_config=None):
    app = Flask(__name__)

    # Load application configuration
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Check required configuration
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing from .env")

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL is missing from .env")

    # Configure logging
    if not app.debug and not app.testing:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        )

    # Initialize extensions
    db.init_app(app)

    # Register database models
    from app import models  # noqa: F401
    from app.models import CapacityAlert, Event, Session, User

    # Configure Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None

    migrate.init_app(app, db)
    login_manager.init_app(app)
    login_manager.login_message_category = "warning"
    csrf.init_app(app)

    # Register Jinja helpers
    app.jinja_env.filters["format_dt"] = format_dt
    app.jinja_env.filters["format_dt_input"] = format_dt_input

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
            except Exception:
                app.logger.exception("Failed to query active capacity alert count.")
                active_alert_count = 0
        return {"active_alert_count": active_alert_count}

    # Register blueprints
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

    from app.routes.public import public_bp
    app.register_blueprint(public_bp)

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

    # Root route
    @app.get("/")
    def home():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard.index"))
        return redirect(url_for("public.public_events"))

    # Health-check route
    @app.get("/health")
    def health():
        return jsonify({
            "status": "success",
            "message": "Event Registration System is running!"
        })

    # Error handlers
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.exception("Unhandled 500 error: %s", error)
        return render_template("errors/500.html"), 500

    return app
