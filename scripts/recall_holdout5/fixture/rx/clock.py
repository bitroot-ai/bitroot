"""The one place the current time comes from."""

from datetime import UTC, datetime


def now() -> datetime:
    return datetime.now(UTC)
