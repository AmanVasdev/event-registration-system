# Decisions

## Decision 1: Partial Unique Index for Active Registrations (Later Reversed)

- **Chose originally:** A full `UniqueConstraint("session_id", "attendee_email", name="unique_attendee_per_session")` across all rows in `registrations`.
- **Rejected originally:** Allowing multiple rows per email per session.
- **Later reversed:** During Milestone 1/3 design, we realized a full unique constraint breaks re-registration after a reservation expires or is cancelled: either the attendee is permanently blocked from registering again, or the app has to mutate the old `expired`/`cancelled` row back to `reserved` (violating strict terminal-state rules and muddying `RegistrationHistory`). We replaced the constraint via Alembic migration `4f67867e06df` with a partial unique index `unique_active_attendee_per_session` on `(session_id, attendee_email) WHERE status IN ('reserved', 'confirmed', 'checked_in')`. This enforces one active seat per email while keeping `cancelled` and `expired` terminal and preserving complete audit history.

## Decision 2: Lazy On-Request Expiry + CLI Command Instead of Background Worker

- **Chose:** Expiring overdue `reserved` rows inside `expire_stale_reservations()` right before capacity checks, registration queries, session views, and dashboard loads, plus a `flask expire-reservations` CLI command.
- **Rejected:** Running a separate Celery/Redis or APScheduler background worker process.
- **Why:** On free-tier Render hosting (which sleeps when idle and charges for extra background worker services), a separate worker adds operational fragility and cost. Lazy transactional expiry guarantees seats are always freed the moment any user or staff member interacts with the system.

## Decision 3: Row-Level `SELECT ... FOR UPDATE` on `sessions` for Concurrency Safety

- **Chose:** Locking the parent `Session` row (`select(Session).where(Session.id == session_id).with_for_update()`) inside the registration creation and transition transaction, paired with a per-session `threading.Lock` fallback only when running on SQLite in tests.
- **Rejected:** Optimistic application-only `COUNT(*)` checks without locking, or storing a denormalized `seats_taken` integer column.
- **Why:** Without locking the parent `Session` row, two concurrent requests seeing `occupied == capacity - 1` can both pass the check and overbook the room. Computing occupancy from `registrations` under a `Session` row lock eliminates race conditions and counter drift at the same time.

## Decision 4: Dedicated Service Layer (`app/services/`) Separate from Blueprints

- **Chose:** Extracting business rules, RBAC helpers, transaction management, CSV handling, and analytics into `app/services/` modules raising typed domain exceptions (`ValidationError`, `ConflictError`, `PermissionDeniedError`, `NotFoundError`).
- **Rejected:** Keeping validation and `db.session.commit()` calls directly inside Flask route handlers (as started in `events.py`).
- **Why:** Multiple entry points (public registration, internal creation, CSV import, dashboard) share identical capacity, expiry, and alert rules. Centralizing them in services prevents duplicated checks and makes unit/concurrency testing straightforward.

## Decision 5: Explicit Lifecycle State Machine with Explanatory Errors

- **Chose:** Enforcing `Reserved -> Confirmed -> Checked In`, `Reserved/Confirmed -> Cancelled`, and `Reserved -> Expired` in `ALLOWED_TRANSITIONS`, returning targeted human-readable explanations on any illegal move (such as attempting to check in a `reserved` attendee without confirming first, or cancelling a `checked_in` attendee).
- **Rejected:** Allowing arbitrary status dropdown edits by organizers.
- **Why:** Front-of-house staff need trustworthy counts and clear guardrails; strict transitions preserve seat accounting and make `RegistrationHistory` unambiguous.

## Decision 6: Server-Rendered Bootstrap 5 + Chart.js Instead of a Separate Frontend

- **Chose:** Server-rendered Jinja2 templates extending `base.html` with Bootstrap 5 and Chart.js via CDN.
- **Rejected:** Building a separate React/Vercel frontend talking to JSON APIs.
- **Why:** A single Flask + Gunicorn deployment avoids split-origin auth/CSRF complexity and keeps server-side pagination, filtering, and role authorization unified.
