# Architecture

## 1. Moving Pieces and How They Talk to Each Other

The application is a server-rendered Flask web application backed by PostgreSQL:

- **WSGI runtime (`run.py`, Gunicorn):** Gunicorn loads `run:app`. `run.py` calls `create_app()` from `app/__init__.py`, which builds the Flask application, wires extensions, registers blueprints and installs error handlers.
- **Flask extensions (`app/extensions.py`):**
  - `Flask-SQLAlchemy` (`db`) and `Flask-Migrate` (`migrate`) own the ORM models, transactions and Alembic migrations.
  - `Flask-Login` (`login_manager`) manages organizer and check-in staff sessions.
  - `Flask-WTF` (`csrf`) enforces CSRF tokens on every POST form.
- **Blueprint route layer (`app/routes/`):** Thin HTTP controllers. They read the request, apply role guards (`@role_required` and per-session access checks), call a service and render a Jinja template or return a CSV/calendar response.
  - `auth` — login/logout.
  - `dashboard` — organizer or staff landing view.
  - `organizer` — staff account creation and activation toggles.
  - `events` — event CRUD, archive and restore.
  - `sessions` — session CRUD, staff assignment, CSV import/export.
  - `registrations` — list, detail, create, transitions and notes.
  - `alerts` — organizer capacity-alert list and dismissal.
  - `public` — public homepage, event calendar, event detail, `.ics` download and self-service reservation.
- **Service layer (`app/services/`):** Owns the business rules, validation, transactions and aggregation:
  - `event_service.py` — event validation (category, safe cover URL, dates), create/update, archive/restore, organizer-only checks.
  - `discovery_service.py` — read-only public queries: searchable/category-filtered event lists, session occupancy grouped by event, public event/session lookup.
  - `session_service.py` — session CRUD, event date-bound checks, capacity reduction checks, occupancy statistics.
  - `staff_service.py` — staff account creation, activation/deactivation and assignment counts.
  - `staff_assignment_service.py` — organizer-only assignment/removal and `user_can_access_session`.
  - `registration_service.py` — concurrency-safe reservation creation (`SELECT ... FOR UPDATE`), lazy reservation expiry, legal status transitions, append-only audit history, server-side search/filter/sort/pagination.
  - `capacity_alert_service.py` — create, resolve and dismiss full-capacity alerts.
  - `csv_service.py` — partial-success CSV import with a per-row report, and formula-safe check-in CSV export.
  - `dashboard_service.py` — KPI queries and Chart.js datasets scoped by role.
  - `exceptions.py` — `ValidationError`, `ConflictError`, `PermissionDeniedError`, `NotFoundError` and related domain errors.
- **Presentation layer (`app/templates/`, `app/static/`):** Jinja2 templates extend a single `base.html`. The base shell switches between the public site header/footer and the authenticated portal sidebar. `app/static/css/app.css` is a small editorial design system (warm off-white surfaces, charcoal type, serif display headings, event photography) layered over Bootstrap 5 for grid and form controls. The public calendar and homepage share the same event-card macro, so event imagery, dates, categories and live seat counts stay consistent. On phones the public header collapses to the brand and menu button, the login page hides the decorative image so the form is immediately visible, and data tables stack into labelled cards instead of scrolling sideways. `app/static/js/app.js` is progressive enhancement only: mobile navigation, sidebar, password reveal, scroll reveals, KPI counters, chart skeletons, file-drop labels, confirmation dialogs and double-submit prevention. Chart.js is loaded only on the two dashboard pages.
- **Database (`app/models/` + PostgreSQL in production, SQLite in tests):** stores `users`, `events`, `sessions`, `registrations`, `staff_assignments`, `registration_history` and `capacity_alerts`.

## 2. Where Each Piece Runs

- **Browser:** renders the HTML/CSS, runs the small interaction script and draws the dashboard charts. No business data is filtered in the browser; search, filters, sorting and pagination all happen on the server.
- **Render web service:** runs `flask --app run.py db upgrade` and then Gunicorn (`gunicorn run:app`), which executes Flask, Jinja2, the service layer and SQLAlchemy's connection pool (`pool_pre_ping=True`, `pool_recycle=280`).
- **Neon PostgreSQL:** the persistent database. It enforces foreign keys, check constraints, partial unique indexes, append-only audit triggers and `SELECT ... FOR UPDATE` row locks.
- **Local development / tests:** the same application factory runs against SQLite. Tests use an isolated temporary SQLite file per test and enable foreign-key enforcement, so the suite exercises real constraints without touching production data.

## 3. Routes at a Glance

| Area | Main routes |
|---|---|
| Public | `/` (landing), `/public/events`, `/public/events/<id>`, `/public/events/<id>/calendar.ics`, `/public/sessions/<id>/register` |
| Auth | `/login`, `/logout` |
| Portal | `/dashboard`, `/events`, `/events/<id>`, `/sessions`, `/sessions/<id>`, `/registrations`, `/registrations/<id>`, `/alerts`, `/staff` |
| Health | `/health` (liveness), `/health/db` (database + migration revision) |

`/` is registered directly on the application with the endpoint name `home`, so `url_for('home')` works from every template. Signed-in users are redirected to `/dashboard`; anonymous visitors see the public landing page.

## 4. End-to-End Request Path: Public Attendee Reserving a Seat

1. An attendee opens `GET /public/events`, chooses an event, then a session.
2. `GET /public/sessions/<session_id>/register` calls `discovery_service.get_public_session`, which returns the session only if its parent event is active (not archived). The route expires overdue reservations, calculates occupied/remaining seats and renders the reservation form with a CSRF token.
3. The attendee submits `POST /public/sessions/<session_id>/register`. `CSRFProtect` validates the token before the route body runs.
4. `registration_service.create_registration(...)`:
   - validates the attendee name and normalizes/validates the email with `email-validator`;
   - locks the target session row (`SELECT ... FOR UPDATE`) inside a transaction;
   - expires any overdue `reserved` rows for that session;
   - rejects an active duplicate email for the same session;
   - counts occupied seats (`reserved + confirmed + checked_in`) and refuses the booking if the session is full;
   - inserts the `Registration` (`status='reserved'`, `expires_at = now + RESERVATION_HOLD_MINUTES`) and an initial `RegistrationHistory` row (`None -> reserved`);
   - calls `sync_capacity_alert(...)`, which creates an alert if this reservation fills the last seat;
   - commits.
5. The route flashes the confirmation and re-renders the page with the updated seat count and hold expiry.

## 5. A Second Path: Organizer Archiving an Event

1. Organizer clicks Archive on `/events` or an event detail page.
2. `POST /events/<id>/archive` passes through `@role_required("organizer")` and calls `event_service.set_event_archived`.
3. The service flips `is_archived`; sessions and registrations are untouched.
4. `event_service.list_events` hides archived events by default; the archived view (`/events?archived=1`) and the restore action bring them back. Public discovery excludes archived events entirely.

## 6. What Was Decided *Not* to Build, and Why

- **Background worker or cron daemon for expiry:** stale reservations are expired transactionally on every capacity-sensitive read/write, with the `flask expire-reservations` CLI command for scheduled/manual sweeps. This avoids a second paid Render service while keeping seat counts correct at request time.
- **Separate SPA frontend:** server-rendered Jinja2 keeps authentication, CSRF, pagination and authorization in one deployment. A React frontend would have required a JSON API and duplicated every permission rule.
- **A component library or CSS framework override:** the public site needed an editorial look that Bootstrap does not provide, so a small custom design system was written instead of adding another dependency. Bootstrap is still present for grid, form and modal utilities.
- **Optional stretch features:** QR badges, waitlists, automated email, speaker management, multi-track conflict detection, surveys and ticket pricing were left out so the ten required goals could be finished and tested properly.
