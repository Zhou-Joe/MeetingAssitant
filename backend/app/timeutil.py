"""Timestamp helpers.

All datetimes are stored naive-UTC (``datetime.utcnow()``). Serializing them
bare makes browsers interpret them as LOCAL time, shifting every displayed
timestamp by the timezone offset (8h in CST). These helpers attach an explicit
UTC marker on the way out so clients convert correctly, and convert to
server-local for date-only labels.
"""

from datetime import datetime, timezone
from typing import Optional


def iso_utc(dt: Optional[datetime]) -> Optional[str]:
    """ISO string with explicit UTC designator ("Z") for naive datetimes."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.isoformat() + "Z"
    return dt.isoformat()


def to_local(dt: Optional[datetime]) -> Optional[datetime]:
    """Interpret a stored naive-UTC datetime in the server's local timezone."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()
