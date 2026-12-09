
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

    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Temporary health-check route
    @app.get("/health")
    def health():
        return jsonify({
            "status": "success",
            "message": "Event Registration System is running!"
        })

    return app
