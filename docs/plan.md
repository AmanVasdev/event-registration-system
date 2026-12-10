# Plan

## 1. Breaking the Work into Sessions / Milestones

The project was completed incrementally across two phases: initial foundation (auth, models, migrations, event CRUD, Gunicorn setup) followed by six implementation milestones:

1. **Milestone 1 — Core Setup, Schema Migration & Base UI:** Added configurable settings (`RESERVATION_HOLD_MINUTES`, `APP_TIMEZONE`, `pool_pre_ping`), UTC datetime utilities, error handlers (403/404/500), shared `base.html` navigation, an Alembic migration adding registration lifecycle timestamps and partial unique active-registration index, `create_app(test_config=...)`, and the `pytest` test harness.
2. **Milestone 2 — Session Management & Staff Assignment:** Built `session_service` and `staff_assignment_service`, event detail pages, session CRUD with event-window and capacity validation, staff assignment/removal, and server-side RBAC enforcement.
3. **Milestone 3 — Registrations, Lifecycle, Locking, Expiry, Alerts & Audit History:** Implemented public self-service registration, `SELECT ... FOR UPDATE` overbooking prevention, automatic holding-window expiry (`expire_stale_reservations` + `flask expire-reservations` CLI), strict status transitions, append-only `RegistrationHistory`, capacity alert creation/dismissal/reappearance, and server-side registration search/filter/sort/pagination.
4. **Milestone 4 — CSV Import & Export:** Built partial-success bulk CSV import with per-row created/duplicate/rejected reporting and formula-safe session check-in CSV export.
5. **Milestone 5 — Analytics Dashboards:** Built `dashboard_service` and Chart.js views for organizer and staff dashboards (sessions today, check-ins today, expired this week, full sessions, status breakdown, session-wise capacity chart, and 14-day check-in trend).
6. **Milestone 6 — Production Hardening, Verification & Documentation:** Verified Alembic schema parity on Neon (`flask db check`), added `Procfile` and `postgres://` URL normalization, expanded tests (including multi-threaded concurrency and error handlers), and completed `docs/` and `SUBMISSION.md`.

## 2. Build Order and Rationale

1. **Foundation & Schema Migration first:** Adding `confirmed_at`, `checked_in_at`, `cancelled_at`, `expired_at` and fixing datetime timezone normalization early prevented downstream rewrites in dashboards and CSV exports.
2. **Sessions & Staff Assignment before Registrations:** Registrations and staff authorization both depend on `sessions` and `staff_assignments`, so getting session boundaries and RBAC right first kept registration logic clean.
3. **Core Registration Lifecycle, Locking, Alerts & History together:** Capacity counting, expiry, audit history, and capacity alerts all fire inside the same registration transaction; building them in one cohesive service ensured invariants never drifted.
4. **CSV & Dashboards last:** Both reuse the registration and session services rather than duplicating capacity or permission logic.

## 3. Estimates vs. Actual Effort

- **Initial foundation (prior commits):** ~4 hours (models, initial migration, login/RBAC, staff creation, event CRUD, Render/Neon setup).
- **Remaining milestones (1–6):** Estimated ~8 hours across 6 milestones; actual execution ran smoothly within that budget because the initial database schema already matched most domain requirements, requiring only one additive Alembic migration (`4f67867e06df`).
- **Debugging / unexpected time:** Fixing `requirements.txt` UTF-16LE encoding, normalizing naive `datetime-local` browser inputs against `DateTime(timezone=True)` Postgres columns, and aligning SQLite test locking with PostgreSQL `FOR UPDATE`.

## 4. What Was Cut When Keeping Scope Tight

All 10 required features were completed and tested. All optional stretch ideas (QR badges, waitlists, automated emails, speaker management, multi-track conflict UI, surveys, ticket pricing) were deliberately left out to avoid diluting focus from correctness, concurrency safety, and test coverage.
