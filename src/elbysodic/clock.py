"""The application clock for stored timestamps and relative time labels.

Production reads the system clock. Tests and snapshot tooling can freeze it
with :func:`freeze_clock`, so seeded demo data and "Today"/"Yesterday" labels
render the same way on every run.
"""

from __future__ import annotations

from datetime import UTC, datetime, tzinfo
from threading import Lock

_lock = Lock()
_frozen: datetime | None = None


def utc_now() -> datetime:
    """Return the current UTC time, or the frozen instant when one is set."""
    with _lock:
        frozen = _frozen
    return frozen if frozen is not None else datetime.now(UTC)


def now(tz: tzinfo | None) -> datetime:
    """Return the current time in `tz` (naive when `tz` is None)."""
    current = utc_now()
    if tz is None:
        return current.astimezone().replace(tzinfo=None)
    return current.astimezone(tz)


def freeze_clock(instant: datetime | None) -> None:
    """Freeze the clock at `instant` (aware), or unfreeze it with `None`."""
    if instant is not None and instant.tzinfo is None:
        raise ValueError("freeze_clock needs a timezone-aware datetime")
    global _frozen
    with _lock:
        _frozen = None if instant is None else instant.astimezone(UTC)
