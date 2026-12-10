# AI Prompts

This log documents the AI-assisted workflow used while completing the Event Registration and Management System, including outputs that had issues and how they were corrected.

## 1. Repository Audit and Milestone Planning

### Prompt
Asked the AI assistant to inspect the entire repository (`app/`, `migrations/`, `docs/`, `config.py`, `requirements.txt`), compare it against the 10 assignment requirements, identify existing working features, missing features, and architectural risks, and plan incremental milestones.

### What we got
A structured audit identifying completed auth/event/model foundations alongside missing session management, registration lifecycle, staff assignment, CSV import/export, Chart.js dashboards, audit history, and capacity alerts. It also surfaced three concrete defects in the baseline repo: `requirements.txt` was saved in UTF-16LE encoding, `app/routes/events.py` parsed naive `datetime-local` values into timezone-aware PostgreSQL columns, and `app/models/registration.py` lacked `confirmed_at`/`checked_in_at`/`cancelled_at` timestamps needed for analytics.

### What we corrected
Converted `requirements.txt` to UTF-8 without BOM, introduced `app/utils/datetime_utils.py` (`parse_form_datetime`, `ensure_utc`, `format_dt`), and added an Alembic migration (`4f67867e06df`) for the missing lifecycle timestamps.

## 2. Alembic Migration Generation for `staff_assignments.assigned_by`

### Prompt
Generated an Alembic migration after adding `assigned_by` to `StaffAssignment` and replacing `unique_attendee_per_session` with a partial unique index on active registration statuses.

### What we got
Alembic autogenerate emitted `batch_op.drop_constraint(None, type_='foreignkey')` in `downgrade()` with a warning that dropping an unnamed constraint would fail if downgraded.

### What we corrected
Manually named the foreign key constraint `'fk_staff_assignments_assigned_by_users'` in both `upgrade()` and `downgrade()` of `migrations/versions/4f67867e06df_add_registration_lifecycle_timestamps_.py` before running `flask db upgrade` against Neon PostgreSQL.

## 3. Route Refactoring in `events.py` and `sessions.py`

### Prompt
Applied targeted edits to add `event_detail` and CSV routes using string-replacement edits.

### What we got
Because the anchor line (`return redirect(url_for(...))`) appeared in multiple functions in the same file, the edit tool inserted the new route snippet at multiple locations, producing duplicate route definitions.

### What we corrected
Immediately inspected the modified files, removed the duplicate route blocks, and verified uniqueness with `pytest` and route registration checks.

## 4. Concurrency Locking Across PostgreSQL and SQLite Tests

### Prompt
Designed concurrent overbooking prevention for `registration_service.create_registration` and wrote a multi-threaded `ThreadPoolExecutor` test against an isolated SQLite test database.

### What we got
`SELECT ... FOR UPDATE` works on PostgreSQL, but SQLite ignores `FOR UPDATE` row locks, meaning multi-threaded test clients on SQLite could still interleave between `SELECT COUNT(*)` and `INSERT` unless serialized.

### What we corrected
Kept PostgreSQL `with_for_update()` for production Neon/Gunicorn concurrency, and added a SQLite-only per-session `threading.Lock` helper (`_get_sqlite_session_lock`) in `registration_service.py` plus `check_same_thread=False` and `PRAGMA foreign_keys=ON` in `tests/conftest.py`.
