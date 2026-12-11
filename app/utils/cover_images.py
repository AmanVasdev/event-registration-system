"""Fallback cover photography for event cards.

Organizers can provide their own cover URL.  When they do not, the public
site uses one of these fixed Unsplash photographs.  Keeping the mapping in
one place means the homepage, event list and event detail page always agree.
"""

from app.constants import DEFAULT_EVENT_CATEGORY

DEFAULT_COVERS = {
    "Conference": "https://images.unsplash.com/photo-1540575467063-178a50c2df87?auto=format&fit=crop&w=1400&q=80",
    "Workshop": "https://images.unsplash.com/photo-1517245386807-bb43f82c33c4?auto=format&fit=crop&w=1400&q=80",
    "Meetup": "https://images.unsplash.com/photo-1511578314322-379afb476865?auto=format&fit=crop&w=1400&q=80",
    "Seminar": "https://images.unsplash.com/photo-1505373877841-8d25f7d46678?auto=format&fit=crop&w=1400&q=80",
    "Networking": "https://images.unsplash.com/photo-1528605248644-14dd04022da1?auto=format&fit=crop&w=1400&q=80",
    "Other": "https://images.unsplash.com/photo-1492684223066-81342ee5ff30?auto=format&fit=crop&w=1400&q=80",
}


def event_cover(event) -> str:
    """Return the organizer's cover or a category-appropriate fallback."""
    if getattr(event, "cover_image_url", None):
        return event.cover_image_url
    return DEFAULT_COVERS.get(
        getattr(event, "category", None) or DEFAULT_EVENT_CATEGORY,
        DEFAULT_COVERS["Other"],
    )
