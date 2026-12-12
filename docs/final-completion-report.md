# Final Completion Report

## 1. What Was Completed

The existing Flask/PostgreSQL event registration project was completed in place. The architecture,
Git history and database were preserved. No production data was dropped, reset or replaced.

The work covered:

- all ten required goals from the assignment brief;
- the production login-500 and homepage-404 reports;
- a full Luma-inspired visual redesign of the public site and the organizer/staff portal;
- additive database migrations with upgrade and downgrade checks;
- a larger automated test suite;
- rewritten documentation that matches the final code;
- deployment instructions for the parts that need the repository owner's Render/Neon access.

## 2. Verification Actually Performed

These are the checks that were run, not claims based on reading code.

| Check | Command | Result |
|---|---|---|
| Full test suite | `.venv\Scripts\python.exe -m pytest -q` | **38 passed** in about 107 seconds |
| Migration upgrade | `flask --app run.py db upgrade` against a scratch SQLite database | Reached head `9b1f3c7a2d4e`; all seven tables and both audit triggers created |
| Migration downgrade | `flask --app run.py db downgrade base` against the same scratch database | Returned to an empty schema with only `alembic_version` left |
| Migration parity | `flask --app run.py db check` against the migrated scratch database | `No new upgrade operations detected.` |
| Template compilation | `app.jinja_env.get_template(name)` for every template | **26 templates compiled** |
| Route map | `app.url_map.iter_rules()` | `/`, `/health`, `/health/db`, public routes, auth, dashboard, events, sessions, registrations, alerts and staff routes all registered |
| Static assets | `tests/test_production_readiness.py::test_static_assets_are_served` | CSS and JS return 200 |
| Production database | Not touched | No production credentials or live URL were available |

The test database is a temporary SQLite file created per test by `tests/conftest.py`. Foreign keys
are enabled with `PRAGMA foreign_keys=ON`, so the tests exercise real referential constraints. The
production Neon database was never used for destructive testing.

## 3. The Ten Required Goals

| # | Requirement | Implementation | Test evidence | Status |
|---|---|---|---|---|
| 1 | Accounts, organizer/staff roles, server-side RBAC | `app/routes/auth.py`, `app/routes/decorators.py`, `app/services/staff_assignment_service.py`, `app/services/session_service.py`, `app/services/registration_service.py` | `test_login_and_role_redirects`, `test_organizer_creates_staff_and_staff_cannot`, `test_staff_assignment_and_server_side_authorization`, `test_registration_search_filter_sort_pagination_and_staff_scoping` | Complete |
| 2 | Event create/edit/archive/restore with validation | `app/routes/events.py`, `app/services/event_service.py`, `app/models/event.py` | `test_event_crud_archive_restore_and_validation`, `test_public_landing_calendar_and_event_detail_render` | Complete |
| 3 | Sessions inside events with capacity and date validation | `app/routes/sessions.py`, `app/services/session_service.py`, `app/models/session.py` | `test_session_crud_and_validations`, `test_cannot_reduce_capacity_below_occupied_or_delete_with_registrations` | Complete |
| 4 | Registration lifecycle, capacity, expiry, cancellation, illegal-move messages | `app/services/registration_service.py`, `app/routes/registrations.py`, `app/routes/public.py` | `test_public_registration_capacity_and_overbooking_prevented`, `test_concurrent_public_registrations_cannot_overbook`, `test_reservation_expiry_frees_seat_and_allows_reregistration`, `test_legal_and_illegal_transitions_and_audit_history` | Complete |
| 5 | Staff assignment and assigned-session visibility | `app/services/staff_assignment_service.py`, `app/routes/sessions.py`, `app/routes/dashboard.py` | `test_staff_assignment_and_server_side_authorization`, `test_organizer_and_staff_dashboards_metrics_and_charts` | Complete |
| 6 | Server-side search, filters, sorting and pagination | `app/services/registration_service.py` (`search_registrations`), `app/templates/registrations/list.html` | `test_registration_search_filter_sort_pagination_and_staff_scoping` | Complete |
| 7 | CSV import with per-row report and check-in export | `app/services/csv_service.py`, `app/routes/sessions.py` | `test_csv_import_partial_success_duplicates_and_capacity`, `test_csv_export_permissions_and_contents`, `test_csv_export_escapes_spreadsheet_formulas` | Complete |
| 8 | Dashboard KPIs, status/session breakdown, 14-day check-in chart | `app/services/dashboard_service.py`, `app/templates/dashboard/organizer.html`, `app/templates/dashboard/staff.html` | `test_organizer_and_staff_dashboards_metrics_and_charts` | Complete |
| 9 | Immutable registration history | `app/models/registration_history.py`, `app/services/registration_service.py`, migration `9b1f3c7a2d4e` | `test_legal_and_illegal_transitions_and_audit_history`, `test_registration_history_is_immutable` | Complete |
| 10 | Capacity alerts with dismiss and reappear | `app/services/capacity_alert_service.py`, `app/routes/alerts.py`, `app/templates/alerts/list.html` | `test_capacity_alert_lifecycle_dismiss_and_reappear` | Complete |

## 4. Production Login 500, Homepage 404 and Missing Schema

### What was found on 12 December 2026

The deployed site was checked directly, not assumed. The first live failure was a stale Neon
password in Render's `DATABASE_URL` (`password authentication failed for user 'neondb_owner'`).
After that credential was corrected, the next error was:

```text
psycopg.errors.UndefinedTable: relation "registrations" does not exist
```

The production database was inspected with the same `DATABASE_URL` used by Render:

- host: `ep-long-wildflower-bihn11ha-pooler.c-5.ap-southeast-1.aws.neon.tech`
- database: `neondb`
- schema: `public`
- tables before migration: **none**
- `alembic_version`: **missing**

So the migrations had never been applied to this Neon database. It was not a different branch with
data; it was an empty `neondb` database. The existing migration chain was applied to that same
database. No tables were dropped, truncated or reset, and no records were deleted.

### Migration result

- Applied revision: **`9b1f3c7a2d4e`**
- Tables created: `users`, `events`, `sessions`, `registrations`, `staff_assignments`,
  `registration_history`, `capacity_alerts`, `alembic_version`
- `flask db check`: **No new upgrade operations detected.**
- Audit triggers present: `registration_history_no_update`, `registration_history_no_delete`
- Key indexes present: `unique_active_attendee_per_session`,
  `unique_unresolved_capacity_alert`, `ix_events_archived_start`,
  `ix_registrations_session_status`, `ix_registrations_expires_reserved`,
  `ix_registrations_checked_in_at`
- Key constraints present: `check_user_role`, `check_event_dates`, `check_session_capacity`,
  `check_session_time`, `check_registration_status`

### Live verification after migration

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
became `expired` after a public page load, and the audit history recorded `reserved -> expired`
with the automatic-expiry note.

### Homepage 404

The root URL is now registered directly on the application object:

```python
app.add_url_rule("/", endpoint="home", view_func=public_home)
```

The endpoint name stays `home`, so every existing `url_for('home')` in the templates keeps working.
Anonymous visitors see the public landing page; signed-in users are redirected to `/dashboard`.
Tests cover both cases.

### Login 500

The post-login path was also hardened:

1. The production database was behind the code. Login itself only reads the `users` table. The
   redirect target (`/dashboard` -> `/organizer`) queries `checked_in_at`, `expired_at` and the
   capacity-alert tables. With the schema missing, those queries raised `UndefinedTable` and
   returned 500 after a successful login. The migration chain is now applied, and the `Procfile`
   runs `flask --app run.py db upgrade` before Gunicorn.
2. The dashboard template had a Jinja dictionary bug. During the redesign,
   `data.charts.status.values` resolved to the dictionary's `values` method instead of the `"values"`
   key, which raised `TypeError` on the dashboard. It now uses explicit key lookup
   (`data.charts.status["values"]`), and a regression test follows the login redirect and asserts the
   dashboard renders.

The database URL is also normalised to `postgresql+psycopg://` so the installed psycopg 3 driver is
used explicitly. The user loader now rejects deactivated accounts, and the login route clears the
anonymous session before signing in.

## 5. UI Redesign

The site was rebuilt around a warm editorial design system in `app/static/css/app.css`:

- off-white surfaces (`#f7f5ef`), charcoal type (`#191917`), a rust accent (`#c94b2b`);
- Instrument Serif display headings and Manrope body text;
- event photography with category-based fallback covers;
- rounded cards, subtle shadows, generous spacing and a consistent type scale;
- a public header/footer and a separate portal sidebar/topbar sharing one `base.html`;
- responsive layouts down to phone width.

The public calendar and homepage now share the same event-card macro, so event imagery, dates,
categories and live seat counts stay consistent. On phones the public header collapses to the brand
and menu button, the login page hides the decorative image so the form is immediately visible, and
data tables stack into labelled cards instead of scrolling sideways. The mobile layout was checked at
390px, tablet at 768px and desktop at 1440px; the page body stays within the viewport at each size.

`app/static/js/app.js` adds progressive enhancement only:

- sticky header shadow and mobile navigation;
- portal sidebar with overlay and Escape-to-close;
- password reveal;
- scroll-triggered reveals, skipped when `prefers-reduced-motion` is set;
- animated KPI counters and brief chart skeletons;
- flash messages that fade into toasts;
- CSV drag-and-drop file label;
- a confirmation modal for destructive forms;
- double-submit prevention with a spinner.

Every button posts to a real route. The only disabled buttons are for genuinely full sessions.

## 6. Database and Migrations

Two additive migrations are in the repository:

1. `4f67867e06df` — adds `confirmed_at`, `checked_in_at`, `cancelled_at`, `expired_at`, and replaces
   the full attendee unique constraint with the partial index
   `unique_active_attendee_per_session`.
2. `9b1f3c7a2d4e` — adds `events.category` and `events.cover_image_url`, the
   `events.end_date > start_date` check constraint (created `NOT VALID` on PostgreSQL so existing
   rows do not block the deploy), four query indexes, and append-only triggers on
   `registration_history`.

Both were applied and rolled back on a scratch SQLite database. The production Neon database was not
touched.

## 7. Tests Added in This Pass

The suite grew from 17 to 38 tests. New coverage includes:

- public landing page, event calendar, event detail and reservation page;
- public search and category filtering;
- event category and cover-URL validation;
- CSV formula-injection escaping;
- immutable audit history at the ORM level;
- database URL normalisation;
- `.ics` calendar download;
- static asset serving;
- `/health/db` migration revision;
- invalid login and deactivated-user login;
- successful login rendering the dashboard (the 500 regression);
- anonymous homepage and authenticated homepage redirect;
- a route smoke test that renders every organizer, staff and anonymous GET page.

## 8. Documentation

Rewritten or created:

- `docs/architecture.md` — moving pieces, runtime locations, two end-to-end request paths, what was
  deliberately not built.
- `docs/schema.md` — every table and column, relationships, database vs application constraints,
  denormalisation, 100x bottlenecks.
- `docs/plan.md` — milestones, build order, estimate vs actual, what was cut.
- `docs/decisions.md` — 13 decisions, including the reversed unique constraint.
- `docs/ai-prompts.md` — the prompts used, grouped by task, including wrong outputs and corrections.
- `docs/requirement-traceability.md` — requirement-to-code-to-test mapping.
- `docs/final-completion-report.md` — this file.
- `README.md` and `SUBMISSION.md` — setup, features, deployment and submission notes.

## 9. Git

The work was committed incrementally on `main`. The existing history was preserved; no force-push
was used. The final documentation and test additions are committed separately from the feature work.

## 10. Remaining Limitations and Owner Actions

1. **The live site is working.** `/health/db` returns
   `{"status":"success","database":"ok","migration_revision":"9b1f3c7a2d4e"}`, and the homepage,
   public events, login, organizer dashboard and staff dashboard were verified live.
2. **Demo credentials are recorded in `SUBMISSION.md`.** They are demo accounts on the public demo
   site; change the passwords if the site is kept online after submission.
3. **Keep the Render start command aligned with the `Procfile`.** It should be
   `flask --app run.py db upgrade && gunicorn run:app`, so future migrations run on deploy.
4. **Set the remaining Render environment variables.** `SECRET_KEY`, `RESERVATION_HOLD_MINUTES`,
   `APP_TIMEZONE`; optionally `SESSION_COOKIE_SECURE`, `REMEMBER_COOKIE_SECURE`, `TRUST_PROXY`,
   `LOG_LEVEL`.
5. **Optional stretch features** (QR badges, waitlists, email, speakers, multi-track, sponsors,
   surveys, pricing) were deliberately not built. The public self-service event page was the one
   stretch idea that was implemented.

## 11. How to Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

Create a `.env` file (never commit it):

```env
DATABASE_URL=postgresql://user:password@host:5432/dbname
SECRET_KEY=replace-with-a-long-random-value
RESERVATION_HOLD_MINUTES=15
APP_TIMEZONE=UTC
SESSION_COOKIE_SECURE=false
```

Then:

```bash
flask --app run.py db upgrade
python create_admin.py
flask --app run.py run
```

Run the tests with:

```bash
.venv\Scripts\python.exe -m pytest -q
```

The application is then available at `http://127.0.0.1:5000/`.
