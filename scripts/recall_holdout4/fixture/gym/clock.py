"""Time, in the studio's own time zone."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


def now(studio_tz: str) -> datetime:
    return datetime.now(ZoneInfo(studio_tz))
