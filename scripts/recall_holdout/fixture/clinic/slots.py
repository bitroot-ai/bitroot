"""Appointment slot arithmetic."""

from __future__ import annotations

from datetime import datetime, timedelta

SLOT_MINUTES = 15


def round_up(minutes: int) -> int:
    return -(-minutes // SLOT_MINUTES) * SLOT_MINUTES


def end_of(start: datetime, minutes: int) -> datetime:
    return start + timedelta(minutes=round_up(minutes))


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end
