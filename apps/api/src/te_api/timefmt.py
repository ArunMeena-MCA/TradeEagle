"""Timestamps in API responses are always explicit UTC ISO-8601 strings."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def iso_utc(v: Any) -> str | None:
    """ISO string with an explicit UTC offset.

    SQLite hands back naive datetimes (the timezone is dropped on storage); they are UTC by construction
    (``utcnow``). Without the offset a browser would parse them as local time and show wrong "x ago" values.
    """
    if v is None:
        return None
    if isinstance(v, datetime):
        return (v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)).isoformat()
    return str(v)
