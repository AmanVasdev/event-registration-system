from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func

from app.extensions import db
from app.models import Event, Registration, Session, StaffAssignment, User
from app.services.capacity_alert_service import OCCUPYING_STATUSES
from app.services.registration_service import VALID_STATUSES, expire_stale_reservations
from app.services.session_service import get_sessions_with_stats
from app.utils.datetime_utils import ensure_utc, get_app_timezone, utcnow


def _day_bounds_utc(local_date) -> tuple[datetime, datetime]:
    tz = get_app_timezone()
    start_local = datetime(local_date.year, local_date.month, local_date.day, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def get_dashboard_data(actor) -> dict:
    """Compute KPI metrics, session summaries, and Chart.js datasets scoped by role."""
    expire_stale_reservations(commit=True)

    tz = get_app_timezone()
    now_local = utcnow().astimezone(tz)
    today_date = now_local.date()
    today_start_utc, today_end_utc = _day_bounds_utc(today_date)

    # Current calendar week (Monday 00:00 local -> +7 days)
    week_start_date = today_date - timedelta(days=today_date.weekday())
    week_start_utc, _ = _day_bounds_utc(week_start_date)
    _, week_end_utc = _day_bounds_utc(week_start_date + timedelta(days=6))

    staff_user_id = actor.id if actor.role == "staff" else None
    session_stats = get_sessions_with_stats(
        staff_user_id=staff_user_id,
        include_archived=False,
    )
    session_ids = [item["session"].id for item in session_stats]

    # Sessions happening today (overlaps today's window)
    sessions_today = [
        item
        for item in session_stats
        if ensure_utc(item["session"].start_time) < today_end_utc
        and ensure_utc(item["session"].end_time) >= today_start_utc
    ]
    sessions_at_capacity = [item for item in session_stats if item["is_full"]]

    status_counts = {st: 0 for st in VALID_STATUSES}
    checkins_today = 0
    expired_this_week = 0

    # 14-day window including today
    days = [today_date - timedelta(days=offset) for offset in range(13, -1, -1)]
    window_start_utc, _ = _day_bounds_utc(days[0])
    checkins_by_day: dict = defaultdict(int)

    session_status_map: dict[int, dict[str, int]] = {
        sid: {st: 0 for st in VALID_STATUSES} for sid in session_ids
    }

    if session_ids:
        status_rows = (
            db.session.query(Registration.session_id, Registration.status, func.count(Registration.id))
            .filter(Registration.session_id.in_(session_ids))
            .group_by(Registration.session_id, Registration.status)
            .all()
        )
        for sid, st, cnt in status_rows:
            if st in status_counts:
                status_counts[st] += cnt
                session_status_map[sid][st] += cnt

        checkins_today = (
            db.session.query(func.count(Registration.id))
            .filter(
                Registration.session_id.in_(session_ids),
                Registration.checked_in_at.is_not(None),
                Registration.checked_in_at >= today_start_utc,
                Registration.checked_in_at < today_end_utc,
            )
            .scalar()
            or 0
        )

        expired_this_week = (
            db.session.query(func.count(Registration.id))
            .filter(
                Registration.session_id.in_(session_ids),
                Registration.status == "expired",
                Registration.expired_at.is_not(None),
                Registration.expired_at >= week_start_utc,
                Registration.expired_at < week_end_utc,
            )
            .scalar()
            or 0
        )

        recent_checkins = (
            db.session.query(Registration.checked_in_at)
            .filter(
                Registration.session_id.in_(session_ids),
                Registration.checked_in_at.is_not(None),
                Registration.checked_in_at >= window_start_utc,
                Registration.checked_in_at < today_end_utc,
            )
            .all()
        )
        for (checked_dt,) in recent_checkins:
            local_day = ensure_utc(checked_dt).astimezone(tz).date()
            checkins_by_day[local_day] += 1

    # Chart payloads
    status_chart = {
        "labels": [st.replace("_", " ").title() for st in VALID_STATUSES],
        "values": [status_counts[st] for st in VALID_STATUSES],
    }

    session_chart = {
        "labels": [item["session"].title[:28] for item in session_stats],
        "occupied": [item["occupied"] for item in session_stats],
        "capacity": [item["session"].capacity for item in session_stats],
        "checked_in": [session_status_map[item["session"].id]["checked_in"] for item in session_stats],
    }

    checkins_14d_chart = {
        "labels": [d.strftime("%d %b") for d in days],
        "values": [checkins_by_day.get(d, 0) for d in days],
    }

    upcoming_sessions = [
        item for item in session_stats
        if ensure_utc(item["session"].start_time) >= now_local.astimezone(timezone.utc)
    ][:5]

    recent_query = (
        Registration.query.join(Session, Registration.session_id == Session.id)
        .join(Event, Session.event_id == Event.id)
        .filter(Event.is_archived.is_(False))
    )
    if staff_user_id is not None:
        recent_query = recent_query.join(
            StaffAssignment, StaffAssignment.session_id == Session.id
        ).filter(StaffAssignment.user_id == staff_user_id)
    recent_registrations = (
        recent_query.order_by(Registration.reserved_at.desc(), Registration.id.desc())
        .limit(6)
        .all()
    )

    return {
        "kpis": {
            "sessions_today": len(sessions_today),
            "checkins_today": checkins_today,
            "expired_this_week": expired_this_week,
            "sessions_at_capacity": len(sessions_at_capacity),
            "total_sessions": len(session_stats),
            "total_registrations": sum(status_counts.values()),
            "total_events": (
                Event.query.filter_by(is_archived=False).count()
                if actor.role == "organizer" else None
            ),
            "total_staff": (
                User.query.filter_by(role="staff", is_active=True).count()
                if actor.role == "organizer" else None
            ),
        },
        "sessions_today": sessions_today,
        "sessions_at_capacity": sessions_at_capacity,
        "session_stats": session_stats,
        "status_counts": status_counts,
        "upcoming_sessions": upcoming_sessions,
        "recent_registrations": recent_registrations,
        "charts": {
            "status": status_chart,
            "sessions": session_chart,
            "checkins_14d": checkins_14d_chart,
        },
    }
