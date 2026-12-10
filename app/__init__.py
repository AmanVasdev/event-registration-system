
from flask import Flask, jsonify

from config import Config
from app.extensions import db, migrate, login_manager, csrf


def create_app():
    app = Flask(__name__)

    # Load application configuration
    app.config.from_object(Config)

    # Check required configuration
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is missing from .env")

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL is missing from .env")

    # Initialize extensions
    db.init_app(app)

    # Register database models
    from app import models
    from app.models import User

    # Configure Flask-Login
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None

    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Register authentication routes
    from app.routes.auth import auth
    app.register_blueprint(auth)

    # Register dashboard routes
    from app.routes.dashboard import dashboard
    app.register_blueprint(dashboard)
    
    # Register organizer routes
    from app.routes.organizer import organizer
    app.register_blueprint(organizer)
    # Register event routes
    from app.routes.events import events
    app.register_blueprint(events)

    # Health-check route
    @app.get("/health")
    def health():
        return jsonify({
            "status": "success",
            "message": "Event Registration System is running!"
        })

    return app
