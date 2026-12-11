"""Small values shared by models, services and templates."""

EVENT_CATEGORIES = (
    "Conference",
    "Workshop",
    "Meetup",
    "Seminar",
    "Networking",
    "Other",
)

DEFAULT_EVENT_CATEGORY = "Conference"

# Used to keep a CSV export from becoming a spreadsheet formula when a name or
# note starts with one of these characters.
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

MAX_SESSION_CAPACITY = 100_000
MAX_CSV_ROWS = 5_000
MAX_EVENT_DESCRIPTION_LENGTH = 10_000
