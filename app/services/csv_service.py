import csv
import io

from app.constants import CSV_FORMULA_PREFIXES, MAX_CSV_ROWS
from app.extensions import db
from app.models import Registration, Session
from app.services.exceptions import (
    ConflictError,
    DuplicateRegistrationError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.services.registration_service import (
    create_registration,
    get_session_registrations,
    normalize_and_validate_email,
)
from app.utils.datetime_utils import format_dt

_FORMULA_PREFIXES = CSV_FORMULA_PREFIXES


def _safe_csv_cell(value: str | None) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def import_registrations_csv(session_id: int, file_storage, actor) -> dict:
    """Bulk-import attendees from a CSV file into a session (organizer only).

    Returns a summary dictionary with counts and per-row outcome details.
    """
    if getattr(actor, "role", None) != "organizer":
        raise PermissionDeniedError("Only organizers can bulk-import registrations.")

    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")
    if session_obj.event.is_archived:
        raise ConflictError("Cannot import registrations into an archived event.")

    if not file_storage or not getattr(file_storage, "filename", ""):
        raise ValidationError("Please select a CSV file to upload.")

    raw_bytes = file_storage.read()
    if not raw_bytes:
        raise ValidationError("The uploaded CSV file is empty.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("CSV file must be UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationError("CSV file is missing a header row.")

    # Map normalized header names -> original header keys
    header_map = {h.strip().lower(): h for h in reader.fieldnames if h and h.strip()}
    name_key = header_map.get("attendee_name") or header_map.get("name")
    email_key = header_map.get("attendee_email") or header_map.get("email")

    if not name_key or not email_key:
        raise ValidationError(
            "CSV must include 'attendee_name' (or 'name') and 'attendee_email' (or 'email') columns."
        )

    rows_report = []
    counts = {"total": 0, "created": 0, "duplicate": 0, "rejected": 0}

    for row_num, row in enumerate(reader, start=2):
        raw_name = (row.get(name_key) or "").strip()
        raw_email = (row.get(email_key) or "").strip()

        # Skip completely blank trailing lines
        if not raw_name and not raw_email:
            continue

        counts["total"] += 1

        if counts["total"] > MAX_CSV_ROWS:
            counts["rejected"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": raw_email,
                    "outcome": "rejected",
                    "reason": f"Row limit of {MAX_CSV_ROWS} exceeded.",
                }
            )
            continue

        if not raw_name:
            counts["rejected"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": raw_email,
                    "outcome": "rejected",
                    "reason": "Attendee name is required.",
                }
            )
            continue

        try:
            clean_email = normalize_and_validate_email(raw_email)
        except ValidationError as exc:
            counts["rejected"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": raw_email,
                    "outcome": "rejected",
                    "reason": str(exc),
                }
            )
            continue

        try:
            create_registration(
                session_id=session_obj.id,
                attendee_name=raw_name,
                attendee_email=clean_email,
                actor=actor,
                note="Bulk CSV import.",
            )
            counts["created"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": clean_email,
                    "outcome": "created",
                    "reason": "Reservation created.",
                }
            )
        except DuplicateRegistrationError as exc:
            counts["duplicate"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": clean_email,
                    "outcome": "duplicate",
                    "reason": str(exc),
                }
            )
        except ConflictError as exc:
            counts["rejected"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": clean_email,
                    "outcome": "rejected",
                    "reason": str(exc),
                }
            )
        except ValidationError as exc:
            counts["rejected"] += 1
            rows_report.append(
                {
                    "row": row_num,
                    "name": raw_name,
                    "email": clean_email,
                    "outcome": "rejected",
                    "reason": str(exc),
                }
            )

    if counts["total"] == 0:
        raise ValidationError("CSV file contained no attendee rows.")

    return {
        "counts": counts,
        "rows": rows_report,
    }


def export_session_checkin_csv(session_id: int, actor) -> tuple[str, str]:
    """Generate a check-in sheet CSV for a session and return (filename, csv_content)."""
    session_obj = db.session.get(Session, session_id)
    if session_obj is None:
        raise NotFoundError("Session not found.")

    registrations: list[Registration] = get_session_registrations(session_id, actor)

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "Attendee Name",
            "Attendee Email",
            "Status",
            "Reserved At",
            "Confirmed At",
            "Checked In At",
            "Cancelled At",
            "Expired At",
            "Session",
            "Event",
        ]
    )

    for reg in registrations:
        writer.writerow(
            [
                _safe_csv_cell(reg.attendee_name),
                _safe_csv_cell(reg.attendee_email),
                _safe_csv_cell(reg.status),
                format_dt(reg.reserved_at),
                format_dt(reg.confirmed_at) if reg.confirmed_at else "",
                format_dt(reg.checked_in_at) if reg.checked_in_at else "",
                format_dt(reg.cancelled_at) if reg.cancelled_at else "",
                format_dt(reg.expired_at) if reg.expired_at else "",
                _safe_csv_cell(session_obj.title),
                _safe_csv_cell(session_obj.event.title),
            ]
        )

    filename = f"checkin-session-{session_obj.id}.csv"
    return filename, output.getvalue()
