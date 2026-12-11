# Decisions

## Decision 1: Partial Unique Index for Active Registrations (Later Reversed)

- **Chose originally:** A full `UniqueConstraint("session_id", "attendee_email", name="unique_attendee_per_session")` across every row in `registrations`.
- **Rejected originally:** Allowing multiple rows per email per session.
- **Later reversed:** A full unique constraint breaks re-registration after a reservation expires or is cancelled: either the attendee is permanently blocked, or the app has to rewrite the old `expired`/`cancelled` row back to `reserved`, which violates the terminal-state rules and muddies `RegistrationHistory`. Migration `4f67867e06df` replaced it with a partial unique index `unique_active_attendee_per_session` on `(session_id, attendee_email) WHERE status IN ('reserved', 'confirmed', 'checked_in')`. This keeps one active seat per email while allowing a fresh row after a cancelled or expired attempt, and preserves the complete trail.

## Decision 2: Lazy On-Request Expiry Instead of a Background Worker

- **Chose:** Expiring overdue `reserved` rows inside `expire_stale_reservations()` immediately before capacity checks, registration lists, session views, dashboard loads and public pages, plus a `flask expire-reservations` CLI command for scheduled sweeps.
- **Rejected:** Celery/Redis, APScheduler or a dedicated render worker.
- **Why:** A second paid service would add deployment and monitoring complexity to a free-tier project. Lazy expiry guarantees that the moment anybody looks at a session, the seat count is correct. The CLI command covers the case where nobody visits the site for a while.

## Decision 3: `SELECT ... FOR UPDATE` on the Session Row

- **Chose:** Locking the parent `Session` row inside the registration-creation and transition transactions, with a per-session `threading.Lock` fallback only for SQLite tests.
- **Rejected:** An unlocked `COUNT(*)` check or a denormalised `seats_taken` column.
- **Why:** Two concurrent requests can both see "one seat left" and both insert unless the row is locked. Deriving occupancy from active registrations under a lock removes the race and the counter drift at the same time.

## Decision 4: Dedicated Service Layer

- **Chose:** Business rules, RBAC helpers, transactions, CSV handling and analytics in `app/services/`, with typed exceptions (`ValidationError`, `ConflictError`, `PermissionDeniedError`, `NotFoundError`).
- **Rejected:** Keeping validation and `db.session.commit()` inside route handlers.
- **Why:** Public registration, internal creation, CSV import and staff transitions all share the same capacity, expiry and alert rules. Putting them in one place avoids four slightly different copies and makes the concurrency tests possible.

## Decision 5: Strict Lifecycle State Machine with Explanatory Errors

- **Chose:** `Reserved -> Confirmed -> Checked In`, `Reserved/Confirmed -> Cancelled`, `Reserved -> Expired`, with a specific message for every illegal move.
- **Rejected:** A free status dropdown for organizers.
- **Why:** Front-of-house counts need to be trustworthy. A staff member who tries to check in a still-reserved attendee gets "This registration must be confirmed before it can be checked in", not a silent failure or a corrupted state.

## Decision 6: Server-Rendered Jinja2 + Chart.js, Not a Separate SPA

- **Chose:** Server-rendered Jinja2 extending one `base.html`, with Chart.js loaded only on the two dashboards.
- **Rejected:** A React/Vercel frontend calling a JSON API.
- **Why:** One deployment keeps authentication, CSRF, role checks, pagination and filtering in one place. A split frontend would have duplicated every permission rule and added cross-origin session handling for no user-visible gain.

## Decision 7: Register `/` on the Application Object

- **Chose:** `public.home()` defined in `app/routes/public.py` but attached in `create_app()` with `app.add_url_rule("/", endpoint="home", view_func=public_home)`.
- **Rejected:** Giving the public blueprint a `url_prefix` and changing every `url_for` call to `public.home`.
- **Why:** The production site returned 404 on `/`, and the root route was not reliably registered on the application object. Registering the view under the endpoint name `home` preserves every existing `url_for('home')` in templates while making the root URL real. The view redirects signed-in users to the dashboard so the public landing page does not replace the portal experience.

## Decision 8: A Small Custom Design System Over Bootstrap

- **Chose:** A warm off-white/charcoal editorial layer in `app/static/css/app.css`, with Instrument Serif display headings and Manrope body text, on top of Bootstrap's grid and form controls.
- **Rejected:** Buying or importing a full theme, or using default Bootstrap styling.
- **Why:** The brief asked for an event-photography look that default Bootstrap cannot produce. Writing roughly one CSS file was faster than adopting a component framework and fighting its defaults. Bootstrap stays for accessible form controls and responsive utilities, which is where it is genuinely useful.

## Decision 9: Cover Images Are Validated Absolute HTTP(S) URLs

- **Chose:** `event_service._validate_cover_url` accepts only absolute `http`/`https` URLs up to 500 characters.
- **Rejected:** Uploading files to local disk (ephemeral on Render) and accepting arbitrary URL schemes.
- **Why:** Local uploads disappear on redeploy unless object storage is added. A strict scheme allow-list prevents `javascript:` or `data:` values reaching an `<img src>` or CSS `url()`. Missing covers fall back to a category-appropriate Unsplash photograph, so the site never looks broken.

## Decision 10: The Audit Trail Is Protected Twice

- **Chose:** SQLAlchemy `before_flush` listeners raise `ImmutableHistoryError`, and migration `9b1f3c7a2d4e` creates PostgreSQL triggers that reject `UPDATE` and `DELETE` on `registration_history`.
- **Rejected:** Relying only on the absence of edit/delete routes.
- **Why:** "No route exists" is not the same as "cannot be rewritten". A future script, an admin query or a bug could still mutate rows. The triggers close that door at the database level; the ORM listener gives a readable error during development and in SQLite tests.

## Decision 11: Deploy the New Check Constraint as `NOT VALID`

- **Chose:** `events.end_date > start_date` is created with `postgresql_not_valid=True` on PostgreSQL.
- **Rejected:** Adding a validating constraint in one step.
- **Why:** The production database already contains rows created before the constraint existed. A validating `ALTER TABLE` fails if any historical row violates it, which would block the deploy. `NOT VALID` protects existing rows while enforcing the rule on every new insert and update. A later migration can validate it after a data check.

## Decision 12: Normalise Provider Database URLs Explicitly

- **Chose:** Rewriting `postgres://` and `postgresql://` to `postgresql+psycopg://` in `config.py`, leaving explicit driver URLs untouched.
- **Rejected:** Trusting SQLAlchemy's default driver resolution, or adding psycopg2 just to satisfy the old default.
- **Why:** The project installs psycopg 3. Naming the driver makes local, test and production environments use the same code path and removes a common deployment failure where SQLAlchemy tries to import a driver that is not installed. The normaliser is covered by a unit test so a future dependency change cannot silently break it.

## Decision 13: Never Reset the Production Database

- **Chose:** Additive Alembic migrations (`4f67867e06df`, then `9b1f3c7a2d4e`) that preserve existing users, events and registrations.
- **Rejected:** Recreating the schema with `db.drop_all()`/`db.create_all()` or pointing the app at a fresh Neon branch.
- **Why:** The brief explicitly says to preserve production data. Additive migrations can be reviewed, rolled back and applied to an existing database. They are also the only honest way to claim the deployed app kept its history.
