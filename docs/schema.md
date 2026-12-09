# Database Schema Design

## 1. Tables, Columns and Data Types

The database uses PostgreSQL. I have divided the system into separate tables to keep the data organized and reduce unnecessary duplication.

### 1. Users

Stores the accounts of organizers and check-in staff.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique user ID |
| name | VARCHAR(120) | User's full name |
| email | VARCHAR(255) | Login email |
| password_hash | VARCHAR(255) | Securely hashed password |
| role | VARCHAR(30) | Organizer or check-in staff |
| created_at | TIMESTAMP | Account creation time |
| updated_at | TIMESTAMP | Last update time |

### 2. Events

Stores the main information about each event.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique event ID |
| title | VARCHAR(200) | Event name |
| description | TEXT | Event description |
| location | VARCHAR(255) | Event location |
| start_date | TIMESTAMP | Event start |
| end_date | TIMESTAMP | Event end |
| is_archived | BOOLEAN | Whether the event is archived |
| created_by | Integer (Foreign Key) | Organizer who created it |
| created_at | TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | Last update time |

### 3. Sessions

An event can contain multiple sessions. This table stores their individual details.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique session ID |
| event_id | Integer (Foreign Key) | Parent event |
| title | VARCHAR(200) | Session name |
| location | VARCHAR(255) | Session location |
| start_time | TIMESTAMP | Session start |
| end_time | TIMESTAMP | Session end |
| capacity | Integer | Maximum allowed registrations |
| created_at | TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | Last update time |

### 4. Registrations

Stores attendee registrations for individual sessions.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique registration ID |
| session_id | Integer (Foreign Key) | Registered session |
| attendee_name | VARCHAR(120) | Attendee name |
| attendee_email | VARCHAR(255) | Attendee email |
| status | VARCHAR(20) | Current registration status |
| reserved_at | TIMESTAMP | Reservation time |
| expires_at | TIMESTAMP, Nullable | Reservation expiry time |
| confirmed_at | TIMESTAMP, Nullable | Confirmation time |
| checked_in_at | TIMESTAMP, Nullable | Check-in time |
| cancelled_at | TIMESTAMP, Nullable | Cancellation time |
| created_at | TIMESTAMP | Creation time |
| updated_at | TIMESTAMP | Last update time |

The possible statuses are reserved, confirmed, checked-in, cancelled and expired.

### 5. Staff Assignments

Connects check-in staff to sessions.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique assignment ID |
| user_id | Integer (Foreign Key) | Assigned staff member |
| session_id | Integer (Foreign Key) | Assigned session |
| assigned_by | Integer (Foreign Key) | User who made the assignment |
| assigned_at | TIMESTAMP | Assignment time |

### 6. Registration History

Stores an audit trail of registration status changes.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique history ID |
| registration_id | Integer (Foreign Key) | Related registration |
| old_status | VARCHAR(20), Nullable | Previous status |
| new_status | VARCHAR(20) | New status |
| actor_id | Integer (Foreign Key), Nullable | User responsible |
| note | TEXT, Nullable | Additional explanation |
| created_at | TIMESTAMP | Time of change |

This table is append-only so previous history is preserved.

### 7. Capacity Alerts

Stores alerts when a session reaches its registration capacity.

| Column | Data Type | Purpose |
|---|---|---|
| id | Integer (Primary Key) | Unique alert ID |
| session_id | Integer (Foreign Key) | Related session |
| dismissed_at | TIMESTAMP, Nullable | Time the alert was dismissed |
| created_at | TIMESTAMP | Alert creation time |

An alert can be dismissed and a new alert can appear when the session becomes full again after capacity is freed and then filled again.

---

## 2. Relationships

The database contains the following relationships:

- **Users to Events:** One-to-many. One organizer can create multiple events.
- **Events to Sessions:** One-to-many. One event can contain multiple sessions.
- **Sessions to Registrations:** One-to-many. One session can have multiple registrations.
- **Registrations to Registration History:** One-to-many. A registration can have multiple history records.
- **Users to Sessions:** Many-to-many through the Staff Assignments table. A staff member can work on multiple sessions, and a session can have multiple assigned staff members.
- **Sessions to Capacity Alerts:** One-to-many. A session can generate multiple capacity alerts over time.

Foreign keys connect the related records and maintain referential integrity.

## 3. Database Constraints and Application-Level Validation

I have divided validation between the database and application code.

### Database-enforced constraints

- Primary keys ensure every record has a unique identity.
- Foreign keys prevent references to non-existing users, events, sessions or registrations.
- Unique email addresses prevent duplicate user accounts.
- A unique constraint on session_id and attendee_email prevents duplicate attendee registrations for the same session.
- A unique constraint on user_id and session_id prevents duplicate staff assignments.
- NOT NULL constraints protect required fields.
- CHECK constraints ensure capacity is positive and status values are valid.
- Database transactions protect registration and capacity updates from partial completion.

### Application-level constraints

- Role-based permissions determine which users can perform specific actions.
- Registration status transitions are validated against the allowed lifecycle.
- Reservation expiry is checked using the configured holding period.
- Session dates must be logically valid.
- Business rules determine whether an event or session can be archived or modified.
- CSV imports validate individual rows and report created, duplicate and rejected records.

I use database constraints for rules that must remain correct regardless of how data is inserted. Application code handles business workflows that require more context and user-friendly error messages.

For capacity management, the application locks the relevant session row inside a database transaction before checking available capacity and creating a registration. This prevents concurrent requests from exceeding the session limit.

## 4. Deliberate Denormalisation

I have avoided unnecessary denormalisation in the initial design.

For example, I do not store the registration count directly in the Events or Sessions table. The count can be calculated from the Registrations table using the statuses that occupy capacity.

This avoids maintaining duplicate information and prevents inconsistencies when registrations are cancelled or expire.

The dashboard can use aggregate SQL queries for its statistics. If performance becomes an issue later, frequently requested summaries could be cached or maintained using carefully controlled counters.

## 5. What Could Break First at 100x the Data?

At 100 times the current data volume, I would expect performance problems in a few areas:

1. **Registration queries:** Searching and filtering large numbers of registrations could become slower. Proper indexes on session_id, attendee_email, status and relevant timestamps would help.

2. **Dashboard queries:** Calculating statistics across a large registration history could become expensive. Aggregation, caching and precomputed summaries could improve performance.

3. **CSV imports:** Large imports could consume significant memory and processing time. Batch processing would be more suitable.

4. **Audit history:** The history table would grow continuously. Indexing, archiving older records and possibly partitioning could help.

5. **Concurrent registrations:** Popular sessions could experience row-lock contention because multiple requests compete for the same capacity.

I would first measure actual query performance using PostgreSQL query plans and application monitoring. I would then optimize the areas that show the biggest bottlenecks rather than introducing unnecessary complexity early.