"""Horodatage UTC naif (format stocke par MongoDB / pymongo)."""
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
