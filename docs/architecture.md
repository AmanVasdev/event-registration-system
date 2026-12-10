# Architecture

## 1. Moving Pieces and How They Talk to Each Other

The application is a server-rendered Flask web application backed by PostgreSQL:

- **Web Server / WSGI Runtime (`run.py`, `gunicorn`):** Receives HTTP requests on Render and passes them to the Flask application created by `create_app()` in `app/__init__.py`.
- **Flask Extensions (`app/extensions.py`):**
  - `Flask-SQLAlchemy` (`db`) and `Flask-Migrate` (`migrate`) manage ORM models, transactions, and Alembic migrations.
  - `Flask-Login` (`login_manager`) manages authenticated sessions for organizers and check-in staff.
  - `Flask-WTF` (`csrf`) enforces CSRF tokens on all POST forms.
- **Blueprint Route Layer (`app/routes/`):** Thin HTTP controllers (`auth`, `dashboard`, `organizer`, `events`, `sessions`, `public`, `registrations`, `alerts`) that parse requests, enforce role-based guards (`@role_required` and session-access checks), invoke services, and render Jinja2 templates or return CSV responses.
- **Service Layer (`app/services/`):** Owns all business rules, validation, state transitions, row-level locking, CSV parsing/export, capacity alert synchronization, and dashboard aggregation:
  - `session_service.py`: session CRUD, event date boundary validation, capacity reduction checks.
  - `staff_assignment_service.py`: organizer-only staff assignment and `user_can_access_session` checks.
  - `registration_service.py`: concurrent-safe reservation creation (`SELECT ... FOR UPDATE`), automatic reservation expiry, legal status transitions, append-only audit history, and server-side search/filter/sort/pagination.
  - `capacity_alert_service.py`: creating/resolving/dismissing full-capacity alerts.
  - `csv_service.py`: partial-success CSV import with per-row reports and formula-safe check-in CSV export.
  - `dashboard_service.py`: KPI queries and Chart.js datasets scoped by role.
- **Templates & Browser Client (`app/templates/`):** Server-rendered Bootstrap 5 templates (`base.html` plus feature templates) and Chart.js (loaded via CDN on dashboard pages) for interactive analytics.
- **Database (`app/models/` + Neon PostgreSQL):** Stores `users`, `events`, `sessions`, `registrations`, `staff_assignments`, `registration_history`, and `capacity_alerts`.

## 2. Where Each Piece Runs

- **Browser:** Renders Bootstrap 5 HTML/CSS and executes Chart.js scripts on the organizer/staff dashboards.
- **Render Web Service:** Runs Gunicorn (`gunicorn run:app`) hosting the Flask application, Jinja2 rendering, service-layer logic, and SQLAlchemy connection pool (`pool_pre_ping=True`).
- **Neon Managed PostgreSQL:** Hosts the persistent relational database, enforcing check constraints, foreign keys, partial unique indexes, and row-level locks (`FOR UPDATE`).

## 3. End-to-End Request Path: Public Attendee Reserving a Seat

1. An attendee opens `GET /public/sessions/<session_id>/register` via the public events page (`/` -> `/public/events`).
2. `public_register` verifies the session exists and its parent event is not archived, runs `expire_stale_reservations(session_id)` to free any overdue holds, computes remaining capacity, and renders the CSRF-protected reservation form.
3. The attendee submits `POST /public/sessions/<session_id>/register` with name and email. `CSRFProtect` validates the CSRF token before the route runs.
4. `public_register` calls `registration_service.create_registration(...)`:
   - Validates name and normalizes/validates email with `email-validator`.
   - Locks the target `sessions` row (`SELECT ... FROM sessions WHERE id = :id FOR UPDATE`) inside a database transaction so concurrent requests serialize cleanly.
   - Expires any overdue `reserved` rows for that session.
   - Checks `unique_active_attendee_per_session` (`reserved`, `confirmed`, `checked_in`) to reject active duplicates.
   - Counts occupied seats (`reserved + confirmed + checked_in`); if `occupied >= session.capacity`, rolls back and raises `ConflictError`.
   - Inserts the `Registration` (`status='reserved'`, `expires_at=now + RESERVATION_HOLD_MINUTES`) and an initial `RegistrationHistory` row (`None -> reserved`).
   - Calls `sync_capacity_alert(session)`: if the new reservation fills the last seat, creates an unresolved `CapacityAlert`.
   - Commits the transaction.
5. The route flashes confirmation details and re-renders the updated seat availability.

## 4. What We Decided *Not* to Build, and Why

- **Background worker / cron daemon for expiry:** Instead of running a separate Celery/Redis worker on free-tier hosting, stale reservations are expired transactionally on every capacity-sensitive read/write (`create_registration`, `transition_registration_status`, session/registration views, and dashboard loads), supplemented by the `flask expire-reservations` CLI command. This avoids extra infrastructure cost while keeping seat counts accurate at request time.
- **Client-side SPA framework (React/Next.js):** Server-rendered Jinja2 + Bootstrap 5 keeps deployment on a single Render service with zero build pipeline or CORS/API auth duplication.
- **Optional stretch items (QR codes, waitlists, automated emails):** Excluded so all 10 core assignment requirements are thoroughly implemented, tested, and hardened within scope.
