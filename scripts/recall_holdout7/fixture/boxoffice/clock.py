"""The current time, in one place so tests can fix it."""

from datetime import UTC, datetime


def now() -> datetime:
    return datetime.now(UTC)
