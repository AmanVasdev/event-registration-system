# Plan

## 1. How the Work Was Split

I treated the assignment as a series of small sessions rather than one long build. The original
foundation (models, login, event CRUD, first Alembic migration, Render/Neon setup) existed before
this pass, so the remaining work was organised into eight milestones. Each milestone ended with a
green test run and a commit.

1. **Milestone 1 — Core setup, schema migration and base UI.** Verified the application factory and
   test harness, added `RESERVATION_HOLD_MINUTES`, `APP_TIMEZONE`, connection-pool settings, UTC
   datetime helpers and the 403/404/500 handlers. Wrote the `4f67867e06df` migration that adds
   `confirmed_at`, `checked_in_at`, `cancelled_at` and `expired_at`, and replaces the old full
   unique constraint with a partial unique index for active registrations.
2. **Milestone 2 — Sessions and staff assignment.** Built `session_service` and
   `staff_assignment_service`, session CRUD with event-window and capacity checks, staff
   assignment/removal, event detail pages, and server-side role checks.
3. **Milestone 3 — Registration lifecycle, locking, expiry, alerts and audit history.** Implemented
   public self-service registration, `SELECT ... FOR UPDATE` overbooking prevention, lazy reservation
   expiry plus the `flask expire-reservations` command, a strict status state machine, append-only
   `RegistrationHistory`, capacity alerts (create, dismiss, reappear), and server-side
   search/filter/sort/pagination.
4. **Milestone 4 — CSV import and export.** Added partial-success bulk import with a per-row
   created/duplicate/rejected report, and a formula-safe check-in sheet export.
5. **Milestone 5 — Dashboards.** Built `dashboard_service` and the Chart.js organizer/staff
   dashboards: sessions today, check-ins today, expirations this week, full sessions, status
   breakdown, per-session capacity and a fourteen-day check-in trend.
6. **Milestone 6 — Production hardening and tests.** Added the `Procfile`, `pool_pre_ping`,
   secure-cookie/proxy configuration, error pages, and expanded the pytest suite. Checked Alembic
   revision parity on an empty database.
7. **Milestone 7 — Public discovery site, editorial redesign and service refactor.** Registered `/`
   on the application object so `url_for('home')` works everywhere, added a public event calendar,
   event detail pages, `.ics` download and public reservation pages. Moved event and staff queries
   into `event_service.py`, `discovery_service.py` and `staff_service.py`. Added event
   `category`/`cover_image_url`, the `9b1f3c7a2d4e` migration (new columns, check constraint, query
   indexes, append-only triggers), and the full warm editorial design system in `app.css`. Added
   tests for the public site, discovery filters, CSV formula escaping, audit immutability and URL
   normalisation.
8. **Milestone 8 — Documentation and verification.** Re-ran the complete suite, compiled every
   template, exercised the migration up and down on a scratch SQLite database, and rewrote the
   documentation against the final code.

## 2. Build Order and Why

1. **Schema and datetime handling first.** Adding lifecycle timestamps and normalising
   `datetime-local` input early stopped every later feature — dashboards, CSV export, expiry — from
   depending on ambiguous timestamps.
2. **Sessions and staff before registrations.** Registration authorisation needs both a session and
   a staff assignment to check against, so fixing those boundaries first kept the registration
   service simple.
3. **Capacity, expiry, history and alerts in one pass.** All four happen inside the same transaction.
   Building them together meant the invariant "occupied seats are derived from active rows" was
   never temporarily violated.
4. **CSV and dashboards after the core.** Both reuse the registration and session services rather
   than duplicating capacity or permission logic.
5. **Public site and visual redesign last.** Once the domain rules were stable, the presentation
   layer could be rebuilt without moving business logic. The service extraction in this milestone
   was mostly a code-organisation change, not a behaviour change.

## 3. Estimate vs. Actual

- **Original foundation (before this pass):** roughly 4 hours — models, initial migration, login,
  staff creation, event CRUD, first Render/Neon deployment.
- **Milestones 1–6:** estimated around 8 hours; the core work fit that budget because the original
  schema already covered most of the domain.
- **Milestone 7 redesign and discovery work:** the largest single block. The public requirement was
  the optional stretch idea, and the visual brief asked for a complete redesign, so this took
  roughly another full milestone of template, CSS and test work.
- **Where the time actually went:** debugging, not typing. The two biggest surprises were the
  `requirements.txt` file being saved as UTF-16LE (which made `pip install` fail with a confusing
  parse error) and Jinja's dictionary attribute lookup making `data.charts.status.values` resolve
  to the dict method instead of the list. Both are documented in `docs/ai-prompts.md`.

## 4. What Was Cut

All ten required goals are implemented and exercised by the test suite. The optional ideas (QR
badges, waitlists, automated email, speaker management, multi-track conflict detection, surveys,
ticket pricing) were deliberately left out. The one stretch idea that was built — a public event page
for self-service registration — was chosen because it made the redesign meaningful and reused the
existing registration service rather than adding a new subsystem.

The project still has no background worker. Reservation expiry is lazy and transactional, with a CLI
command for scheduled sweeps. That is a deliberate trade-off documented in `docs/decisions.md`, not
an unfinished feature.
