"""Monthly reports for clinic owners."""

from __future__ import annotations

from collections import Counter

from . import db


def monthly_counts(clinic_id: str, month: str) -> dict[str, int]:
    rows = [a for a in db.rows("appointments", clinic_id=clinic_id) if a["start"][:7] == month]
    return dict(Counter(a["status"] for a in rows))
