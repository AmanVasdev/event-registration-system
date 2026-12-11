# Database Schema Design

## 1. Tables, Columns and Data Types

The database uses PostgreSQL (`DateTime(timezone=True)` for all timestamps, stored in UTC).

### 1. `users`

Stores accounts of organizers and check-in staff.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `name` | VARCHAR(120) | NOT NULL, user's full name |
| `email` | VARCHAR(255) | UNIQUE, indexed, NOT NULL |
| `password_hash` | VARCHAR(255) | NOT NULL, Werkzeug password hash |
| `role` | VARCHAR(20) | NOT NULL, `CHECK (role IN ('organizer', 'staff'))` |
| `is_active` | BOOLEAN | NOT NULL, default `True` |
| `created_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

### 2. `events`

Stores conferences/workshops managed by organizers.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `title` | VARCHAR(200) | NOT NULL |
| `description` | TEXT | Nullable |
| `category` | VARCHAR(40) | NOT NULL, default `Conference`; validated against the allowed list in `event_service` |
| `cover_image_url` | VARCHAR(500) | Nullable; must be an absolute `http(s)` URL |
| `venue` | VARCHAR(255) | NOT NULL |
| `start_date` | TIMESTAMP WITH TIME ZONE | NOT NULL |
| `end_date` | TIMESTAMP WITH TIME ZONE | NOT NULL |
| `is_archived` | BOOLEAN | NOT NULL, default `False` |
| `created_by` | Integer | FK -> `users.id`, NOT NULL |
| `created_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

Category is used by the public discovery filters. `cover_image_url` lets an organizer attach photography to the public card without allowing `javascript:` or other unsafe schemes.

### 3. `sessions`

Individual scheduled sessions inside an event.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `event_id` | Integer | FK -> `events.id`, indexed, NOT NULL |
| `title` | VARCHAR(200) | NOT NULL |
| `description` | TEXT | Nullable |
| `start_time` | TIMESTAMP WITH TIME ZONE | NOT NULL |
| `end_time` | TIMESTAMP WITH TIME ZONE | NOT NULL, `CHECK (end_time > start_time)` |
| `location` | VARCHAR(255) | NOT NULL |
| `capacity` | Integer | NOT NULL, `CHECK (capacity > 0)` |
| `created_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

### 4. `registrations`

Stores attendee registrations per session and lifecycle timestamps.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `session_id` | Integer | FK -> `sessions.id`, indexed, NOT NULL |
| `attendee_name` | VARCHAR(120) | NOT NULL |
| `attendee_email` | VARCHAR(255) | Indexed, NOT NULL |
| `status` | VARCHAR(20) | NOT NULL, `CHECK (status IN ('reserved', 'confirmed', 'checked_in', 'cancelled', 'expired'))` |
| `reserved_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |
| `expires_at` | TIMESTAMP WITH TIME ZONE | Nullable (set for `reserved`, cleared on confirmation/cancellation) |
| `confirmed_at` | TIMESTAMP WITH TIME ZONE | Nullable |
| `checked_in_at` | TIMESTAMP WITH TIME ZONE | Nullable |
| `cancelled_at` | TIMESTAMP WITH TIME ZONE | Nullable |
| `expired_at` | TIMESTAMP WITH TIME ZONE | Nullable |
| `created_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

Partial unique index `unique_active_attendee_per_session` on `(session_id, attendee_email)` `WHERE status IN ('reserved', 'confirmed', 'checked_in')` prevents active double-registration while allowing an attendee whose prior reservation was cancelled or expired to reserve again with a fresh row.

### 5. `staff_assignments`

Connects check-in staff to assigned sessions.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `user_id` | Integer | FK -> `users.id`, NOT NULL |
| `session_id` | Integer | FK -> `sessions.id`, NOT NULL |
| `assigned_by` | Integer | FK -> `users.id`, Nullable |
| `assigned_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

Unique constraint `unique_staff_session_assignment` on `(user_id, session_id)`.

### 6. `registration_history`

Append-only audit trail of registration creation, status transitions, and staff notes.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `registration_id` | Integer | FK -> `registrations.id`, indexed, NOT NULL |
| `old_status` | VARCHAR(20) | Nullable (`NULL` on initial creation) |
| `new_status` | VARCHAR(20) | NOT NULL |
| `changed_by` | Integer | FK -> `users.id`, Nullable (`NULL` for public or system expiry) |
| `note` | TEXT | Nullable |
| `changed_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |

History is append-only at two levels:

- **Application level:** SQLAlchemy `before_flush` listeners raise `ImmutableHistoryError` if a loaded history row is updated or deleted.
- **Database level:** PostgreSQL triggers `registration_history_no_update` and `registration_history_no_delete` (created in migration `9b1f3c7a2d4e`) reject `UPDATE`/`DELETE` on the table, so even a direct SQL client cannot rewrite the trail.

### 7. `capacity_alerts`

Tracks full-capacity alerts per session so dismissed alerts stay hidden while full, resolve when seats reopen, and reappear if the session fills back up.

| Column | Data Type | Constraints / Purpose |
|---|---|---|
| `id` | Integer | Primary Key |
| `session_id` | Integer | FK -> `sessions.id`, indexed, NOT NULL |
| `created_at` | TIMESTAMP WITH TIME ZONE | NOT NULL |
| `dismissed_at` | TIMESTAMP WITH TIME ZONE | Nullable |
| `resolved_at` | TIMESTAMP WITH TIME ZONE | Nullable |

Partial unique index `unique_unresolved_capacity_alert` on `(session_id)` `WHERE resolved_at IS NULL` guarantees at most one open alert per session at any time.

---

## 2. Relationships (One-to-Many vs. Many-to-Many)

- **Users -> Events:** One-to-many (`events.created_by`).
- **Events -> Sessions:** One-to-many (`sessions.event_id`).
- **Sessions -> Registrations:** One-to-many (`registrations.session_id`).
- **Registrations -> Registration History:** One-to-many (`registration_history.registration_id`).
- **Users <-> Sessions:** Many-to-many via `staff_assignments` (`user_id`, `session_id`).
- **Sessions -> Capacity Alerts:** One-to-many (`capacity_alerts.session_id`).

## 3. Database Constraints vs. Application-Level Constraints

### Database-enforced
- Primary keys and foreign keys across all 7 tables.
- `CHECK` constraints on `users.role`, `events.end_date > start_date`, `sessions.capacity > 0`, `sessions.end_time > start_time`, and `registrations.status`.
- Unique constraints/indexes on `users.email`, `staff_assignments(user_id, session_id)`, active `registrations(session_id, attendee_email)`, and unresolved `capacity_alerts(session_id)`.
- Performance indexes added in migration `9b1f3c7a2d4e`: `events(is_archived, start_date)`, `registrations(session_id, status)`, a partial `registrations(expires_at) WHERE status = 'reserved'`, and `registrations(checked_in_at)`.
- Append-only triggers on `registration_history` (`registration_history_no_update`, `registration_history_no_delete`).
- Row-level locking (`SELECT ... FOR UPDATE` on `sessions`) inside database transactions to prevent concurrent overbooking.

`check_event_dates` is created with `NOT VALID` on PostgreSQL so an existing production database with historical rows can deploy safely; new and updated rows are still checked immediately.

### Application-level
- Role-based authorization (`organizer` vs `staff`) and session-level staff assignment checks.
- Event category must be one of the allowed values, and cover images must be absolute `http(s)` URLs.
- Session start/end times bounded within parent event `start_date` and `end_date`, and blocking edits/registrations on archived events.
- Registration status state-machine validation (`reserved -> confirmed -> checked_in`, `reserved/confirmed -> cancelled`, `reserved -> expired`) with explanatory rejection messages.
- Automatic holding-window expiry calculation (`RESERVATION_HOLD_MINUTES`).
- CSV row-by-row validation and partial-success reporting.

## 4. Deliberate Denormalisation

No seat-count column is stored on `sessions` or `events`. Occupied seat counts are computed directly from `registrations` (`status IN ('reserved', 'confirmed', 'checked_in')`) inside the locked transaction. This avoids drift between a cached counter and actual rows when reservations expire or cancel. Similarly, `registrations.status` represents the current state while `registration_history` records every transition and timestamp.

## 5. What Would Break First at 100x the Data?

1. **Row-lock contention on popular `sessions`:** Serializing concurrent `create_registration` calls with `FOR UPDATE` on a single session row could create wait queues under extreme burst traffic.
2. **Search and dashboard queries on `registrations`:** `ILIKE '%...%'` queries over `attendee_name` and `attendee_email` would still become full scans. Migration `9b1f3c7a2d4e` adds `(session_id, status)`, partial `(expires_at)` and `(checked_in_at)` indexes, but the text search needs PostgreSQL `pg_trgm` GIN indexes next.
3. **On-request expiry sweep:** Running `expire_stale_reservations()` across all sessions during list/dashboard requests would scan `registrations` frequently; the partial index on `(expires_at) WHERE status = 'reserved'` narrows it, and moving periodic sweeps to a scheduled cron job (`flask expire-reservations`) would offload request latency entirely.
4. **Synchronous CSV import:** Large multi-thousand-row CSVs processed row-by-row in one HTTP request could hit Gunicorn request timeouts; background job queuing or batched inserts would be needed.
