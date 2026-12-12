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
production data. The final run was **36 passed**.

## Current production status (12 December 2026)

The new code is deployed, but the live site cannot reach Neon because the password in Render's
`DATABASE_URL` is stale. The live `/health/db` endpoint reports:

```json
{"status":"error","database":"unreachable","stage":"connect","error_type":"OperationalError"}
```

The full Render-side error is `password authentication failed for user 'neondb_owner'`. The Neon
host is reachable over IPv4; this is a credential problem, not a code or network problem.

To restore the live site:

1. Open the Neon dashboard for this project and copy the current connection string.
2. In Render, open the existing web service, go to **Environment**, and replace `DATABASE_URL` with
   the current Neon string. Save the change.
3. Redeploy the service (Render usually redeploys automatically after an environment change).
4. Open `/health/db`. It should return
   `{"status":"success","database":"ok","migration_revision":"9b1f3c7a2d4e"}`.
5. If the revision is older, run `flask --app run.py db upgrade` in a Render shell, or make sure the
   start command is `flask --app run.py db upgrade && gunicorn run:app`.
6. Check `/`, `/public/events`, `/login`, the organizer dashboard and the staff dashboard.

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
- The login-500 investigation is documented in `docs/final-completion-report.md`. The live blocker
  is the stale Neon password in Render's `DATABASE_URL`; update it and redeploy, then verify
  `/health/db` and the login flow.

## Demo credentials

> The live URL and real demo credentials were not available in the development environment. Fill
> these in after deploying and seeding the production database. Never commit real production
> secrets to `.env` or to this file.

| Role | Email | Password |
|------|-------|----------|
| organizer | `<organizer demo email>` | `<organizer demo password>` |
| staff | `<staff demo email>` | `<staff demo password>` |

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
