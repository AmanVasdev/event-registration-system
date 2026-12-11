"""Read-only queries used by the public website."""

from sqlalchemy import func, or_

from app.constants import EVENT_CATEGORIES
from app.extensions import db
from app.models import Event, Session
from app.services.exceptions import NotFoundError
from app.services.session_service import get_sessions_with_stats


def _active_events_query(q: str = "", category: str = ""):
    query = Event.query.filter(Event.is_archived.is_(False))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Event.title.ilike(pattern),
                Event.description.ilike(pattern),
                Event.venue.ilike(pattern),
            )
        )
    if category and category in EVENT_CATEGORIES:
        query = query.filter(Event.category == category)
    return query.order_by(Event.start_date.asc())


def list_public_events(q: str = "", category: str = "") -> list[Event]:
    return _active_events_query(q=q, category=category).all()


def _sessions_by_event(all_stats: list[dict]) -> dict[int, list[dict]]:
    grouped: dict[int, list[dict]] = {}
    for item in all_stats:
        grouped.setdefault(item["session"].event_id, []).append(item)
    return grouped


def _event_totals(stats: list[dict]) -> dict:
    capacity = sum(item["session"].capacity for item in stats)
    occupied = sum(item["occupied"] for item in stats)
    return {
        "session_count": len(stats),
        "capacity": capacity,
        "occupied": occupied,
        "remaining": max(0, capacity - occupied),
        "is_full": capacity > 0 and occupied >= capacity,
    }


def get_homepage_data(q: str = "", category: str = "") -> dict:
    events = list_public_events(q=q, category=category)
    event_ids = {event.id for event in events}
    all_stats = [
        item
        for item in get_sessions_with_stats(include_archived=False)
        if item["session"].event_id in event_ids
    ]
    grouped = _sessions_by_event(all_stats)

    totals = {
        "events": len(events),
        "sessions": len(all_stats),
        "capacity": sum(item["session"].capacity for item in all_stats),
        "occupied": sum(item["occupied"] for item in all_stats),
    }
    totals["remaining"] = max(0, totals["capacity"] - totals["occupied"])

    category_rows = (
        db.session.query(Event.category, func.count(Event.id))
        .filter(Event.is_archived.is_(False))
        .group_by(Event.category)
        .all()
    )
    category_counts = {name: count for name, count in category_rows}
    categories = [
        {"name": name, "count": category_counts.get(name, 0)}
        for name in EVENT_CATEGORIES
    ]

    # A small, honest definition of "featured": the first three upcoming
    # events that actually have sessions to reserve.
    featured = [event for event in events if grouped.get(event.id)][:3]

    return {
        "events": events,
        "sessions_by_event": grouped,
        "featured": featured,
        "featured_ids": {event.id for event in featured},
        "categories": categories,
        "totals": totals,
        "q": q,
        "selected_category": category,
    }


def get_public_event(event_id: int) -> dict:
    event = db.session.get(Event, event_id)
    if event is None or event.is_archived:
        raise NotFoundError("Event not found.")

    stats = get_sessions_with_stats(event_id=event.id, include_archived=False)
    return {
        "event": event,
        "session_stats": stats,
        "totals": _event_totals(stats),
    }


def get_public_session(session_id: int):
    session_obj = db.session.get(Session, session_id)
    if session_obj is None or session_obj.event.is_archived:
        raise NotFoundError("Session not found.")
    return session_obj
