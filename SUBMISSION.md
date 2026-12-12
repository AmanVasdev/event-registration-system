# Submission

## Links

- **GitHub repository:** https://github.com/AmanVasdev/event-registration-system
- **Live application:** `<set your deployed Render URL before final submission>`

## Project overview

Gather is a Flask/PostgreSQL event registration and management system. Organizers publish events and
sessions with real seat capacities, check-in staff manage the door for the sessions they are assigned
to, and attendees reserve seats from a public event site. The application is server-rendered, so
authentication, CSRF, role checks, search, filtering and pagination all happen on the server.

The public site is a Luma-inspired editorial interface: warm off-white surfaces, charcoal type, event
photography, rounded cards and restrained motion. The organizer and staff portal uses the same visual
language with a sidebar, KPI cards and Chart.js analytics.

## Features

- Email/password sign-in with organizer and check-in staff roles.
- Server-side role and session-assignment checks.
- Event create, edit, archive and restore.
- Session create, edit, view and delete with event-window and capacity validation.
- Registration lifecycle: `Reserved -> Confirmed -> Checked In`, cancellation, automatic expiry.
- Overbooking prevention with `SELECT ... FOR UPDATE` on the session row.
- Staff assignment and a staff-only assigned-session list.
- Server-side registration search, filters, sorting and pagination.
- CSV bulk import with a per-row created/duplicate/rejected report.
- Formula-safe check-in CSV export.
- Organizer and staff dashboards with KPIs and Chart.js charts.
- Append-only registration history protected by ORM listeners and PostgreSQL triggers.
- Capacity alerts with a navigation badge, dismissal and reappearance.
- Public event calendar, event detail pages, `.ics` download and self-service reservation.
- Responsive layout, reduced-motion support and progressive-enhancement JavaScript.
- Mobile-first header, login form and stacked data tables with no horizontal page overflow.

## Technology stack

| Layer | What was used | Why |
|---|---|---|
| Frontend | Jinja2, Bootstrap 5 (CDN), custom CSS design system, Chart.js (CDN) | Server-rendered pages with no separate build pipeline; Bootstrap handles grid and form controls, the custom CSS provides the editorial look |
| Backend | Python 3.12, Flask 3.1, Flask-Login, Flask-WTF, Gunicorn | Application-factory structure with a service layer and server-side RBAC |
| Database | PostgreSQL (Neon), SQLAlchemy 2.1, Flask-Migrate/Alembic | Relational constraints, partial unique indexes and row locking |
| Hosting | Render web service + Neon PostgreSQL | Free-tier managed hosting for the app and database |

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Create `.env` in the project root (never commit it):

```env
DATABASE_URL=postgresql://user:password@host:5432/dbname
SECRET_KEY=replace-with-a-long-random-value
RESERVATION_HOLD_MINUTES=15
APP_TIMEZONE=UTC
SESSION_COOKIE_SECURE=false
```

Apply the schema and create the first organizer:

```bash
flask --app run.py db upgrade
python create_admin.py
flask --app run.py run
```

Open `http://127.0.0.1:5000/`.

## Environment configuration

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL connection string. `postgres://` and `postgresql://` are rewritten to `postgresql+psycopg://` |
| `SECRET_KEY` | Yes | Flask session and CSRF signing key |
| `RESERVATION_HOLD_MINUTES` | No (default `15`) | Holding window before a reservation expires |
| `APP_TIMEZONE` | No (default `UTC`) | Timezone for dashboard day boundaries |
| `SESSION_COOKIE_SECURE` | No | Defaults to on when `RENDER` is set |
| `REMEMBER_COOKIE_SECURE` | No | Defaults to on when `RENDER` is set |
| `TRUST_PROXY` | No | Defaults to on when `RENDER` is set |
| `LOG_LEVEL` | No (default `INFO`) | Application log level |

## Database and migrations

The current Alembic head is `9b1f3c7a2d4e`. The migrations are additive and preserve existing data:

- `7e6dec005b18` — initial schema.
- `4f67867e06df` — registration lifecycle timestamps and the partial unique index for active
  registrations.
- `9b1f3c7a2d4e` — event category/cover fields, event date check constraint, query indexes and
  append-only audit triggers.

```bash
flask --app run.py db upgrade
flask --app run.py db current
```

Do not run `db downgrade base` against production. It is only for a scratch database.

## Tests

```bash
.venv\Scripts\python.exe -m pytest -q
```

The suite uses a temporary SQLite database per test, enables foreign keys, and never touches
production data. The final run was **38 passed**.

## Current production status (12 December 2026)

The live site is working:

- **Live URL:** https://event-registration-system-5cio.onrender.com/
- **Alembic revision:** `9b1f3c7a2d4e`
- **Database:** Neon `neondb`, schema `public`
- **Schema check:** `flask db check` reports `No new upgrade operations detected.`

The production database was empty when inspected: no `alembic_version` table and no user tables.
The existing migration chain was applied to that same Neon database. No tables were dropped,
truncated or reset, and no records were deleted. The migration created:

`users`, `events`, `sessions`, `registrations`, `staff_assignments`, `registration_history`,
`capacity_alerts` and `alembic_version`.

Verified indexes include `unique_active_attendee_per_session`,
`unique_unresolved_capacity_alert`, `ix_events_archived_start`,
`ix_registrations_session_status`, `ix_registrations_expires_reserved` and
`ix_registrations_checked_in_at`. Verified constraints include `check_user_role`,
`check_event_dates`, `check_session_capacity`, `check_session_time` and
`check_registration_status`. Both audit triggers (`registration_history_no_update` and
`registration_history_no_delete`) exist.

Live checks after migration:

| Route | Result |
|---|---|
| `/` | `200` |
| `/public/events` | `200` |
| `/login` | `200` |
| Organizer login → `/organizer` | `200` |
| Staff login → `/staff` | `200` |
| `/events`, `/sessions`, `/registrations`, `/alerts` | `200` |
| `/sessions/1/export-csv` | `200`, valid CSV with demo rows |
| `/health` | `200` |
| `/health/db` | `200`, revision `9b1f3c7a2d4e` |
| Unknown URL | `404` |
| Staff opening `/organizer` | `403` |

Reservation expiry was tested live: a seeded `reserved` registration with a past `expires_at`
became `expired` after a public page load, and the audit history recorded
`reserved -> expired` with the automatic-expiry note.

## Demo credentials

| Role | Email | Password |
|------|-------|----------|
| organizer | `organizer@gather.demo` | `GatherDemo!2026#Org` |
| staff | `staff@gather.demo` | `GatherDemo!2026#Staff` |

These are demo accounts on the public demo site. Change the passwords if the site is kept online
after submission.

## Deployment on Render + Neon

1. Create a Neon PostgreSQL database and copy the connection string.
2. Create a Render Web Service from this repository.
3. Set the environment variables listed above. At minimum: `DATABASE_URL`, `SECRET_KEY`,
   `RESERVATION_HOLD_MINUTES`, `APP_TIMEZONE`.
4. Build command: `pip install -r requirements.txt`.
5. Start command: `flask --app run.py db upgrade && gunicorn run:app` (the `Procfile` already
   contains this, so the migration runs on every deploy).
6. If Render has a custom start command in the dashboard, update it to the same value. Otherwise the
   `Procfile` is used and the migration runs automatically.
7. Check `/health` and `/health/db`, then sign in and open the dashboard.
8. Seed demo data and record the demo credentials below.

Render free instances sleep when idle, so the first request after inactivity can take up to about a
minute. That is expected, not a broken deployment.

## Notes for the reviewer

- Production startup runs `flask --app run.py db upgrade` and then Gunicorn (`gunicorn run:app`, also in `Procfile`).
- Reservations in `reserved` status expire after `RESERVATION_HOLD_MINUTES` (default `15`) on
  capacity-sensitive reads/writes, or via `flask expire-reservations`.
- The migrations are additive and designed to preserve existing Neon accounts and events. Apply
  `flask --app run.py db upgrade` before testing the live site.
- The public homepage is `/`; signed-in users are redirected to `/dashboard`.
- The login-500 investigation is documented in `docs/final-completion-report.md`. The live site is
  now working after the Neon schema was created and the demo data was seeded.

## Goal checklist

| # | Goal | Status | Notes |
|---|---|---|---|
| 1 | Accounts and roles | Done | Organizer and staff roles enforced server-side via `@role_required` and session access checks |
| 2 | Events | Done | Create, edit, list (active/archived), detail view, archive and restore |
| 3 | Sessions inside events | Done | Create, edit, view, delete (guarded if registrations exist), event date-bound and capacity validation |
| 4 | Registration lifecycle | Done | Public and internal reservations, strict state machine, auto-expiry, `FOR UPDATE` overbooking prevention |
| 5 | Staff assignment | Done | Organizer assigns/removes staff per session; staff only sees and accesses assigned sessions |
| 6 | Finding registrations | Done | Server-side search, filters, sorting and pagination with total count |
| 7 | CSV bulk import and export | Done | Per-row created/duplicate/rejected report with partial success; formula-safe check-in export |
| 8 | Dashboard | Done | Organizer and staff dashboards with KPIs and Chart.js charts |
| 9 | Audit history | Done | Append-only timeline with creation, transitions, actor, timestamp and notes; ORM and database protections |
| 10 | At-capacity alerts | Done | Alerts at 100% capacity, navigation badge, dismissal, resolution and reappearance |

## How much time was actually spent?

Approximately 12 hours across the initial foundation (models, auth, event management, Render/Neon
setup) and the remaining milestones: sessions and staff, registration lifecycle, CSV, dashboards,
production hardening, the public discovery site and the visual redesign, tests and documentation.

## What would you do next, with another 12 hours?

- Add a Render Cron job calling `flask expire-reservations` on a schedule alongside lazy expiry.
- Add transactional email confirmations and expiry reminders, plus a session waitlist.
- Run a PostgreSQL-backed integration suite in CI to exercise `FOR UPDATE` directly against
  PostgreSQL, in addition to the fast SQLite suite.
- Add `pg_trgm` GIN indexes for the text search if registration volume grows.

## What are you least happy with in this codebase, and why?

- The public discovery queries and the organizer event queries are split between
  `discovery_service.py` and `event_service.py`; a future refactor could merge the read paths into
  one query module.
- Timezone display relies on `APP_TIMEZONE` (default `UTC`) rather than per-user browser timezone
  detection, so organizers running events in a non-UTC timezone should set `APP_TIMEZONE`
  (for example, `Asia/Kolkata`).
- The test suite runs on SQLite for speed. The production row-locking behaviour is exercised by a
  SQLite-only lock fallback in tests, not by a real PostgreSQL instance in CI.
