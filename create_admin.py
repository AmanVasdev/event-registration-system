
from getpass import getpass

from app import create_app
from app.extensions import db
from app.models import User
from werkzeug.security import generate_password_hash


app = create_app()

with app.app_context():
    print("\nCreate the first organizer account\n")

    name = input("Organizer name: ").strip()
    email = input("Organizer email: ").strip().lower()
    password = getpass("Organizer password: ")
    confirm_password = getpass("Confirm password: ")

    if not name or not email:
        raise SystemExit("Name and email are required.")

    if len(password) < 12:
        raise SystemExit("Password must be at least 12 characters.")

    if password != confirm_password:
        raise SystemExit("Passwords do not match.")

    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        raise SystemExit("An account with this email already exists.")

    organizer = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role="organizer",
        is_active=True
    )

    db.session.add(organizer)
    db.session.commit()

    print("\nOrganizer account created successfully!")
