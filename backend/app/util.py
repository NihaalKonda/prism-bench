from datetime import datetime, timezone


def iso(dt: datetime | None) -> str | None:
    """SQLite hands back naive datetimes; they are UTC. Always emit an explicit offset."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()
