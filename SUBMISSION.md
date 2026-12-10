# Submission

## Links

- **GitHub repository:** https://github.com/AmanVasdev/event-registration-system
- **Live application:** <set your deployed Render URL before final submission>

## Notes for the reviewer

- Hosted on Render free tier with Neon serverless PostgreSQL (`SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True}` handles idle DB wakeups). Render free instances sleep when idle, so the first request after inactivity can take up to ~60 seconds.
- Production startup uses Gunicorn (`gunicorn run:app`, also configured in `Procfile`).
- Reservations in `reserved` status automatically expire after `RESERVATION_HOLD_MINUTES` (default `15`) on capacity-sensitive reads/writes, or via `flask expire-reservations`.
- Existing database accounts and events in Neon were preserved across all migrations (`7e6dec005b18` -> `4f67867e06df`).

## Demo credentials

> Note: Existing Neon database users were created prior to this implementation pass. Record the exact demo credentials you seeded/configured on Render below before submitting, and never commit real production secrets to `.env`.

| Role | Email | Password |
|------|-------|----------|
| organizer | `<organizer demo email>` | `<organizer demo password>` |
| staff | `<staff demo email>` | `<staff demo password>` |

## Stack

| Layer | What you used | Why |
|-------|---------------|-----|
| Frontend | Jinja2 templates, Bootstrap 5 (CDN), Chart.js (CDN) | Clean responsive UI with zero separate build pipeline and direct server-side CSRF/auth integration |
| Backend | Python 3.12, Flask 3.1, Flask-Login, Flask-WTF, Gunicorn | Lightweight application-factory architecture with clean service layer and server-side RBAC |
| Database | PostgreSQL (Neon), SQLAlchemy 2.1, Flask-Migrate / Alembic | Relational constraints, partial unique indexes, and `SELECT ... FOR UPDATE` row locking |
| Hosting | Render (web service) + Neon (PostgreSQL) | Free-tier managed hosting for both Gunicorn app and PostgreSQL |

## Goal checklist

| # | Goal | Status | Notes |
|---|------|--------|-------|
| 1 | Accounts and roles | Done | Organizer and staff roles enforced server-side via `@role_required` and session access checks |
| 2 | Events | Done | Create, edit, list (active/archived), detail view, archive, and restore |
| 3 | Sessions inside events | Done | Create, edit, view, delete (guarded if registrations exist), event date-bound and capacity validation |
| 4 | Registration lifecycle | Done | Public & internal reservations, strict state machine (`reserved -> confirmed -> checked_in`, `cancelled`, `expired`), auto-expiry, `FOR UPDATE` overbooking prevention |
| 5 | Staff assignment | Done | Organizer assigns/removes staff per session; staff only sees and accesses assigned sessions |
| 6 | Finding registrations | Done | Server-side search (name/email), filters (event/session/status), sorting, and pagination with total count |
| 7 | CSV bulk import & export | Done | Organizer CSV import with per-row created/duplicate/rejected report and partial success; formula-safe check-in CSV export |
| 8 | Dashboard | Done | Organizer & staff dashboards with KPIs (today's sessions, today's check-ins, weekly expiries, full sessions) and Chart.js charts (status, session-wise, 14-day check-ins) |
| 9 | Audit history | Done | Append-only `RegistrationHistory` timeline recording creation, status transitions, actor, timestamp, and notes |
| 10 | At-capacity alerts | Done | Alerts created at 100% capacity with navbar badge, organizer dismissal, automatic resolution when seats free up, and reappearance when full again |

## How much time did you actually spend?

Approximately 12 hours total across initial foundation (models, auth, event management, Render/Neon setup) and completing all remaining session, registration, CSV, dashboard, alert, test, and documentation milestones.

## What would you do next, with another 12 hours?

- Add a dedicated background cron job / Render Cron calling `flask expire-reservations` on a schedule alongside lazy expiry.
- Add automated transactional email notifications (reservation confirmation links and expiry reminders) and a session waitlist.
- Run a PostgreSQL-backed integration test suite in CI in addition to the fast SQLite suite to exercise `FOR UPDATE` locks directly against PostgreSQL.

## What are you least happy with in this codebase, and why?

- `app/routes/events.py` and `app/routes/organizer.py` from the initial commits still contain direct SQLAlchemy calls inside route handlers instead of going through a dedicated `event_service.py`, unlike the newer `sessions`, `registrations`, `csv`, and `dashboard` modules.
- Timezone display relies on `APP_TIMEZONE` (defaulting to `UTC`) rather than per-user browser timezone detection, so organizers running events in a non-UTC timezone should set `APP_TIMEZONE` in environment variables (e.g., `Asia/Kolkata`).
