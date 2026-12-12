# Requirement Traceability

This document maps every requirement in the original assignment brief (`README.md`) to the code
that implements it and the test that proves it. The brief is the authority; nothing here invents a
requirement that is not in it.

Status meanings:

- **Complete** — implemented and covered by an automated test.
- **Complete, deployment step pending** — the code is finished, but the live environment needs a
  migration or environment variable that only the repository owner can apply.
- **Not built (deliberate)** — an optional stretch idea that was intentionally left out.

## 1. The Ten Required Goals

| # | Original requirement (summary) | Implementation | Status | Work needed | Test evidence |
|---|---|---|---|---|---|
| 1 | **Accounts and roles.** Email/password sign-in, organizer and check-in staff roles. Organizers create/archive events, create sessions and set capacity, and manage registrations for any session. Staff can do the same only for assigned sessions and cannot create events/sessions or change capacity. Enforced on the server. | `app/routes/auth.py`, `app/routes/decorators.py`, `app/services/staff_assignment_service.py`, `app/services/session_service.py`, `app/services/registration_service.py`, `app/services/event_service.py` | Complete | None | `tests/test_auth_and_events.py::test_login_and_role_redirects`, `test_organizer_creates_staff_and_staff_cannot`, `test_event_crud_archive_restore_and_validation`; `tests/test_sessions_and_staff.py::test_staff_assignment_and_server_side_authorization`; `tests/test_registrations_alerts_history.py::test_registration_search_filter_sort_pagination_and_staff_scoping` |
| 2 | **Events.** Create with name, description, start date, end date, venue; edit later; archive and restore. Archiving hides the event from default views without destroying sessions or registrations. | `app/routes/events.py`, `app/services/event_service.py`, `app/models/event.py`, `app/templates/events/*` | Complete | None | `tests/test_auth_and_events.py::test_event_crud_archive_restore_and_validation`; `tests/test_public_pages_and_discovery.py::test_public_landing_calendar_and_event_detail_render` (archived event disappears) |
| 3 | **Sessions inside events.** Each session belongs to one event and has title, start time, duration, location and capacity. Organizers create, edit and delete sessions. Opening an event shows its sessions. | `app/routes/sessions.py`, `app/services/session_service.py`, `app/models/session.py`, `app/templates/sessions/*`, `app/templates/events/detail.html` | Complete | None | `tests/test_sessions_and_staff.py::test_session_crud_and_validations`, `test_cannot_reduce_capacity_below_occupied_or_delete_with_registrations` |
| 4 | **Registration lifecycle.** Name/email per session; `Reserved -> Confirmed -> Checked In`; capacity counts reserved + confirmed + checked in; refuse overbooking; unconfirmed reservations expire after the holding window; cancel from reserved/confirmed but not checked in; every other move rejected with an explanation. | `app/services/registration_service.py`, `app/services/capacity_alert_service.py`, `app/routes/registrations.py`, `app/routes/public.py`, `app/models/registration.py` | Complete | None | `tests/test_registrations_alerts_history.py::test_public_registration_capacity_and_overbooking_prevented`, `test_concurrent_public_registrations_cannot_overbook`, `test_reservation_expiry_frees_seat_and_allows_reregistration`, `test_legal_and_illegal_transitions_and_audit_history` |
| 5 | **Assignment.** Any number of staff per session; a staff member can be assigned to many sessions across events. Only organizers add/remove assignments. Staff see one list of every session they are assigned to. | `app/services/staff_assignment_service.py`, `app/routes/sessions.py`, `app/routes/dashboard.py`, `app/templates/sessions/detail.html`, `app/templates/dashboard/staff.html` | Complete | None | `tests/test_sessions_and_staff.py::test_staff_assignment_and_server_side_authorization`; `tests/test_dashboard.py::test_organizer_and_staff_dashboards_metrics_and_charts` |
| 6 | **Finding registrations.** One list across every visible session, text search over name/email, filters for event/session/status, sorting by reserved time/status/session, pagination with total matches. All server-side. | `app/services/registration_service.py` (`search_registrations`), `app/routes/registrations.py`, `app/templates/registrations/list.html` | Complete | None | `tests/test_registrations_alerts_history.py::test_registration_search_filter_sort_pagination_and_staff_scoping` |
| 7 | **Bulk CSV.** Import an attendee list into a session with a per-row report: created, duplicate, or rejected with a reason; valid rows still created when others fail. Export a session check-in sheet with every attendee and status. | `app/services/csv_service.py`, `app/routes/sessions.py`, `app/templates/sessions/import_csv.html` | Complete | None | `tests/test_csv.py::test_csv_import_partial_success_duplicates_and_capacity`, `test_csv_export_permissions_and_contents`; `tests/test_public_pages_and_discovery.py::test_csv_export_escapes_spreadsheet_formulas` |
| 8 | **Dashboard.** Headline numbers: sessions today, attendees checked in today, registrations expired this week, sessions at capacity. Breakdown by status and by session, plus check-ins per day over fourteen days. | `app/services/dashboard_service.py`, `app/routes/dashboard.py`, `app/templates/dashboard/organizer.html`, `app/templates/dashboard/staff.html` | Complete | None | `tests/test_dashboard.py::test_organizer_and_staff_dashboards_metrics_and_charts` |
| 9 | **Immutable history.** Every registration has a timeline: creation, every status change with old/new status and actor, and staff notes. Nothing can be edited or deleted afterwards, including by organizers. | `app/models/registration_history.py`, `app/services/registration_service.py`, `app/templates/registrations/detail.html`, migration `9b1f3c7a2d4e` | Complete | None | `tests/test_registrations_alerts_history.py::test_legal_and_illegal_transitions_and_audit_history`; `tests/test_public_pages_and_discovery.py::test_registration_history_is_immutable` |
| 10 | **At-capacity alerts.** A full session appears in an alerts area with a navigation badge. An organizer can dismiss it. If a cancellation/expiry frees a seat and the session fills again, the alert returns. | `app/services/capacity_alert_service.py`, `app/routes/alerts.py`, `app/templates/alerts/list.html`, `app/templates/base.html` | Complete | None | `tests/test_registrations_alerts_history.py::test_capacity_alert_lifecycle_dismiss_and_reappear` |

## 2. Production Bugs Named in the Task

| Requirement | Implementation | Status | Work needed | Test evidence |
|---|---|---|---|---|
| `/health` must work | `app/__init__.py` `health()` | Complete | None | `tests/test_auth_and_events.py::test_health_and_error_pages` |
| Valid login must not return HTTP 500 | Login redirects to the dashboard; dashboard queries lifecycle columns and chart data. The code now normalises the database URL, guards the user loader, and the dashboard template uses explicit dictionary keys. | Complete and verified live | Production schema migrated to `9b1f3c7a2d4e`; live organizer and staff logins return 200 | `tests/test_production_readiness.py::test_successful_login_renders_dashboard_without_server_error`, `test_invalid_login_does_not_create_a_session`, `test_deactivated_user_cannot_sign_in`, `test_login_with_csrf_token` |
| Public homepage must work at `/` | `app/routes/public.py` `home()`, registered in `app/__init__.py` as endpoint `home` | Complete | None | `tests/test_public_pages_and_discovery.py::test_public_landing_calendar_and_event_detail_render`; `tests/test_production_readiness.py::test_anonymous_homepage_is_public`, `test_authenticated_homepage_redirects_to_dashboard` |
| Do not hide exceptions with broad `try/except` | Error handlers log with `exc_info`; service exceptions are typed; the only broad catch is the alert-count context processor, which logs the exception and degrades to `0` rather than hiding it. | Complete | None | Code review; `tests/test_auth_and_events.py::test_health_and_error_pages` |
| Do not disable security to make errors disappear | CSRF stays enabled in production; secure cookies default on Render; role checks are server-side; no `WTF_CSRF_ENABLED=False` outside tests. | Complete | None | `tests/test_auth_and_events.py::test_csrf_enforced_when_enabled`; `tests/test_sessions_and_staff.py::test_staff_assignment_and_server_side_authorization` |

## 3. UI and Interaction Requirements

| Requirement | Implementation | Status | Test evidence |
|---|---|---|---|
| Luma-inspired premium redesign: off-white, charcoal, photography, cards, spacing, rounded corners, subtle shadows | `app/static/css/app.css`, `app/templates/base.html`, `_macros.html`, all page templates | Complete | Template compilation check; `tests/test_production_readiness.py::test_static_assets_are_served` |
| Public homepage: navigation, brand, discovery, search, category filters, featured/upcoming events, cards, dates, locations, RSVP, footer | `app/templates/public/home.html`, `app/templates/public/events.html`, `app/templates/base.html`, `_macros.html` | Complete | `tests/test_public_pages_and_discovery.py::test_public_landing_calendar_and_event_detail_render`, `test_public_search_and_category_filter` |
| Mobile-first responsive layout: 390px phone, 768px tablet, 1440px desktop; no horizontal overflow; stacked tables; compact header; login form visible without scrolling | `app/static/css/app.css`, `app/templates/base.html`, `app/templates/auth/login.html`, responsive table markup in dashboard/list/detail templates | Complete | Browser checks at 390px, 768px and 1440px; body width stays within the viewport; `tests/test_route_smoke.py` renders the pages |
| Event detail: cover, information, schedule, venue, capacity, registration action/status | `app/templates/public/event_detail.html`, `app/routes/public.py` | Complete | `tests/test_public_pages_and_discovery.py::test_public_landing_calendar_and_event_detail_render` |
| Polished login | `app/templates/auth/login.html` | Complete | `tests/test_auth_and_events.py::test_login_and_role_redirects` |
| Organizer dashboard: sidebar, KPIs, events, sessions, staff, registrations, search/filters, CSV, alerts, analytics | `app/templates/base.html`, `app/templates/dashboard/organizer.html`, `app/templates/events/*`, `app/templates/sessions/*`, `app/templates/registrations/*`, `app/templates/alerts/list.html`, `app/templates/organizer/create_staff.html` | Complete | `tests/test_dashboard.py`, `tests/test_csv.py`, `tests/test_registrations_alerts_history.py` |
| Staff dashboard: assigned sessions, attendee lists, check-in, search, statuses | `app/templates/dashboard/staff.html`, `app/templates/sessions/*`, `app/templates/registrations/*` | Complete | `tests/test_dashboard.py`, `tests/test_sessions_and_staff.py` |
| Animations: hover, card lift, image zoom, page entrance, scroll reveal, KPI counters, dropdowns, modals, toasts, loading states, skeleton loaders, sidebar, mobile nav, chart rendering | `app/static/css/app.css`, `app/static/js/app.js` | Complete | `tests/test_production_readiness.py::test_static_assets_are_served`; manual browser check |
| Respect `prefers-reduced-motion` | `app/static/css/app.css` media query; `app/static/js/app.js` checks `matchMedia` | Complete | `tests/test_production_readiness.py::test_static_assets_are_served` (asserts the string is present) |
| Every button works; no decorative dead buttons | All forms post to real routes; disabled buttons are only used for genuinely full sessions; confirmation modal submits the original form. | Complete | Route-map check; `tests/test_*` exercise the actions |

## 4. Database and Architecture Requirements

| Requirement | Implementation | Status | Test evidence |
|---|---|---|---|
| Audit models, relationships, migrations, constraints | `app/models/*`, `migrations/versions/*`, `docs/schema.md` | Complete | `flask db upgrade`/`downgrade` on a scratch SQLite database; `tests/conftest.py` enables SQLite foreign keys |
| Do not drop/reset production Neon data | Additive migrations `4f67867e06df` and `9b1f3c7a2d4e`; no `drop_all` outside tests | Complete | Migration review; `docs/decisions.md` Decision 13 |
| New migration explained, created, tested, upgrade/downgrade verified | `migrations/versions/9b1f3c7a2d4e_add_event_discovery_fields_audit_protections_and_indexes.py` | Complete | Manual `flask db upgrade`, `flask db check` and `flask db downgrade base` on `instance/final_migration_check.db`; all succeeded |
| Concurrency protection | `SELECT ... FOR UPDATE` on `sessions`; SQLite-only per-session lock for tests | Complete | `tests/test_registrations_alerts_history.py::test_concurrent_public_registrations_cannot_overbook` |
| Database vs application validation documented | `docs/schema.md` section 3 | Complete | Documentation review |

## 5. Documentation Deliverables

| File | Required question | Status |
|---|---|---|
| `docs/architecture.md` | Moving pieces, how they talk, where each runs, one end-to-end request path, what was not built | Complete |
| `docs/schema.md` | Every table's columns/types, one-to-many vs many-to-many, database vs application constraints, deliberate denormalisation, 100x bottlenecks | Complete |
| `docs/plan.md` | How work was split, build order and why, estimate vs actual, what was cut | Complete |
| `docs/decisions.md` | At least five real decisions, what was rejected and why, at least one reversed | Complete (13 decisions, including the reversed unique constraint) |
| `docs/ai-prompts.md` | Prompts actually used, grouped by task, including at least one wrong output and the correction | Complete |
| `docs/requirement-traceability.md` | This file | Complete |
| `docs/final-completion-report.md` | Requirement-by-requirement completion report | Complete |
| `README.md` | Project overview, setup, run, test, deploy | Complete |
| `SUBMISSION.md` | Links, demo credentials, deployment notes | Complete except live URL and real demo credentials, which require the owner's Render/Neon access |

## 6. Testing and Production Readiness

| Requirement | Implementation | Status | Evidence |
|---|---|---|---|
| Run the complete test suite on an isolated database | `tests/conftest.py` creates a temporary SQLite file per test, enables foreign keys, and never touches production | Complete | `38 passed` on the final run |
| Test auth, authorization, events, sessions, registrations, cancellation, expiry, confirmation, check-in, capacity, concurrency, audit, alerts, CSV, search, filter, pagination, dashboard, homepage, event details, errors | `tests/test_*.py` | Complete | See the test names in sections 1–3 |
| Migration checks | Alembic upgrade/downgrade on a scratch database | Complete | Manual run, output recorded in the final report |
| Application startup, route and template checks | `create_app()` + `app.jinja_env.get_template()` for all 26 templates + `app.url_map.iter_rules()` | Complete | Manual script, output recorded in the final report |
| Static asset checks | `tests/test_production_readiness.py::test_static_assets_are_served` | Complete | Test passes |
| Render/Neon/Gunicorn production configuration | `Procfile`, `config.py`, `run.py`, `SUBMISSION.md` | Complete and verified live | `Procfile` contains `web: flask --app run.py db upgrade && gunicorn run:app`; `config.py` normalises `DATABASE_URL`; `SESSION_COOKIE_SECURE` defaults on Render |
| Never hardcode or print credentials | `config.py` reads environment variables; logging never prints `DATABASE_URL` or `SECRET_KEY`; `.env` is git-ignored | Complete | `git status` shows no `.env`; code review |
| Prepare exact manual deployment steps | `SUBMISSION.md` deployment section | Complete | See `SUBMISSION.md` |

## 7. Optional Stretch Ideas

| Stretch idea | Status |
|---|---|
| Public event page for self-service registration | **Built** — `/`, `/public/events`, `/public/events/<id>`, `/public/sessions/<id>/register` |
| QR-code badges | Not built (deliberate) |
| Waitlist for full sessions | Not built (deliberate) |
| Speaker/topic management | Not built (deliberate) |
| Automated email confirmations/reminders | Not built (deliberate) |
| Multi-track schedule builder with conflict detection | Not built (deliberate) |
| Sponsor/exhibitor booth management | Not built (deliberate) |
| Post-session feedback surveys | Not built (deliberate) |
| Multiple ticket types with pricing | Not built (deliberate) |

## 8. Remaining Work That Requires the Repository Owner

The production backend is now working. The remaining items are operational, not code gaps:

1. **Keep the Render start command aligned with the `Procfile`:** `flask --app run.py db upgrade && gunicorn run:app`.
2. **Set/confirm the remaining Render environment variables:** `SECRET_KEY`,
   `RESERVATION_HOLD_MINUTES`, `APP_TIMEZONE`, and optionally `SESSION_COOKIE_SECURE`,
   `REMEMBER_COOKIE_SECURE`, `TRUST_PROXY`, `LOG_LEVEL`.
3. **Change the demo passwords** if the public demo site will stay online after submission.
4. **Optional:** add a Render Cron job for `flask expire-reservations` alongside the lazy expiry.
