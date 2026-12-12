# AI Prompts

This is the working log of the AI-assisted parts of the build. I used an AI coding assistant for
repository audits, scaffolding, repetitive template edits, test drafting and documentation reviews.
It was not always right. The prompts below are grouped by the job they were doing, in roughly the
order they happened, and include the outputs that were wrong and what I changed.

## 1. Repository Audit and Milestone Planning

**Prompt:** "Read the whole repository — `app/`, `migrations/`, `docs/`, `config.py`,
`requirements.txt`, tests — and compare it against the ten requirements in `README.md`. Tell me what
already works, what is missing, what is risky, and propose milestones. Do not change anything yet."

**What it produced:** A useful gap list: sessions, staff assignment, registration lifecycle, CSV
import/export, dashboards, audit history and capacity alerts were all missing. It also found three
real defects: `requirements.txt` was UTF-16LE, `events.py` parsed `datetime-local` values as naive
datetimes against `DateTime(timezone=True)` columns, and `registrations` had no `confirmed_at`,
`checked_in_at`, `cancelled_at` or `expired_at` columns.

**What I corrected:** Converted `requirements.txt` to UTF-8, created
`app/utils/datetime_utils.py` with `parse_form_datetime`/`ensure_utc`, and wrote migration
`4f67867e06df` for the lifecycle timestamps. I kept the milestone plan but moved the schema and
datetime work to milestone 1, because everything else depended on it.

## 2. Alembic Autogenerate and Unnamed Constraints

**Prompt:** "Generate a migration for the registration lifecycle timestamps and replace the full
unique attendee constraint with a partial unique index for active statuses."

**What it produced:** Autogenerate emitted
`batch_op.drop_constraint(None, type_='foreignkey')` in `downgrade()` for
`staff_assignments.assigned_by`, with a warning that an unnamed constraint cannot be dropped
reliably.

**What I corrected:** Named the foreign key `fk_staff_assignments_assigned_by_users` in both
directions of migration `4f67867e06df` before applying it. I also ran the migration up and down on a
scratch database rather than trusting the generated file.

## 3. Route Insertion Duplicated Code

**Prompt:** "Add an event detail route and the CSV routes to `app/routes/events.py` and
`app/routes/sessions.py` using the existing redirect as the anchor."

**What it produced:** The anchor line appeared in several handlers, so the same route block was
inserted more than once. The application then failed at import time with duplicate endpoint names.

**What I corrected:** Read the modified files, removed the duplicate blocks, and added a route-map
check (`app.url_map.iter_rules()`) to the verification step. This is why later template edits were
done with exact surrounding context instead of a single repeated line.

## 4. Concurrency Locking Across PostgreSQL and SQLite

**Prompt:** "Design overbooking prevention for `create_registration` and write a multi-threaded
test that proves two simultaneous requests cannot take the last seat."

**What it produced:** `SELECT ... FOR UPDATE` on the session row, which is correct for PostgreSQL.
The test, however, runs on SQLite, and SQLite silently ignores `FOR UPDATE`, so the test could still
interleave between the count and the insert.

**What I corrected:** Kept `with_for_update()` for production, and added a SQLite-only per-session
`threading.Lock` in `registration_service.py`. `tests/conftest.py` uses a file-backed SQLite
database with `check_same_thread=False` and `PRAGMA foreign_keys=ON`. The test now proves the
invariant on both engines, and the difference is documented in `docs/decisions.md`.

## 5. Production `/` Returning 404

**Prompt:** "The deployed homepage returns 404 but `/health` is fine. Inspect the route registration
and fix it without changing every template."

**What it produced:** The first draft moved the route into the public blueprint and changed the
endpoint name, which would have required rewriting every `url_for('home')` and risked breaking
links.

**What I corrected:** I registered the view directly on the application object:

```python
app.add_url_rule("/", endpoint="home", view_func=public_home)
```

This keeps the endpoint name `home` stable for every existing `url_for`, while the view redirects
authenticated users to `/dashboard` and renders the public landing page for anonymous visitors. A
test now asserts that `GET /` returns 200 and contains the landing-page copy.

## 6. Rebuilding the Base Template

**Prompt:** "Rewrite `base.html` so the public site and the authenticated portal share one file, with
different headers, sidebars and footers."

**What it produced:** A template with two `{% block content %}` definitions, one in each branch.
Jinja rejects duplicate block names, and every page failed to render.

**What I corrected:** Restructured the file so `{% block content %}` appears exactly once, after the
public/portal shell branches. The flash-message macro is called inside each branch, and the closing
tags are conditional on `current_user.is_authenticated`. I then compiled all templates in a script to
catch the next error before running the suite.

## 7. Jinja Dictionary Attribute Lookup

**Prompt:** "Show the status chart values and the fourteen-day check-in total on the organizer
dashboard."

**What it produced:** `{{ data.charts.status.values[loop.index0] }}` and
`{{ data.charts.checkins_14d.values | sum }}`. In Jinja, `dict.values` resolves to the dictionary's
`values` method, not the `"values"` key, so the page raised `TypeError: 'builtin_function_or_method'
object is not subscriptable`.

**What I corrected:** Used explicit key lookup: `data.charts.status["values"][loop.index0]` and
`data.charts.checkins_14d["values"] | sum`, in both dashboard templates. The chart JavaScript was
already reading the keys correctly.

## 8. Staff Creation Form Broke an Existing Test

**Prompt:** "Add a confirm-password field to the create-staff form and update the route."

**What it produced:** A `confirm_password` WTForms field with an `EqualTo("password")` validator, but
the existing test posted only `name`, `email` and `password`. Validation failed, the form re-rendered
with 200, and the test's assertion that the user existed failed.

**What I corrected:** Removed the server-side `confirm_password` requirement (the browser-side
confirmation is enough for an organizer-created temporary password), kept the password length rule,
and re-ran the auth tests. This was a good reminder that adding a field to a form is a behaviour
change, not a cosmetic one.

## 9. Public Discovery Pages and Editorial Redesign

**Prompt:** "Add a public event calendar, event detail page, calendar download and self-service
registration page. Redesign the whole site in a warm editorial style with event photography, and
keep every existing button working."

**What it produced:** A large first draft of templates and CSS. Most of it was usable, but it
assumed event `category` and `cover_image_url` columns that did not exist, and several links pointed
at routes that had not been registered yet.

**What I corrected:** Added the columns through migration `9b1f3c7a2d4e`, wrote
`event_service._validate_cover_url` so only absolute `http(s)` URLs reach the templates, created
`discovery_service.py` for the read-only public queries, and checked the full route map. I also
replaced the first CSS draft's pure-white background with the warm off-white palette and added
`prefers-reduced-motion` handling, because the first version animated everything.

## 10. Test Expansion and Documentation Review

**Prompt:** "Write tests for the public pages, category filtering, CSV formula escaping, audit
immutability and database-URL normalisation. Then review the docs against the final code and point
out anything that is no longer true."

**What it produced:** Useful tests, but the first version constructed `Event` rows with
`created_by=1` before any user existed, which failed the foreign-key check on the file-backed SQLite
database. The documentation review also flagged stale statements about the schema and the number of
migrations.

**What I corrected:** Passed the real `organizer_user.id` into the event factory, and updated
`docs/schema.md`, `docs/architecture.md`, `docs/plan.md` and `docs/decisions.md` to match the final
code, including the new columns, indexes and triggers. The final suite is 36 tests, run against an
isolated SQLite database, not against production.

## What I Learned About Using the Assistant

The assistant was fastest at scaffolding and slowest at knowing when a small change had a
non-obvious side effect. The useful pattern was: ask for a draft, read the diff, run the tests, then
ask it to explain the part I did not understand. The failures above were caught by tests, template
compilation or an explicit route-map check — not by trusting the output.
