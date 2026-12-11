"""Trainers and the classes they may teach."""

from __future__ import annotations

from . import db


def require_qualified(trainer_id: int, class_name: str) -> None:
    rows = db.fetch("SELECT 1 FROM qualifications WHERE trainer_id = ? AND class_name = ?",
                    trainer_id, class_name)
    if not rows:
        raise PermissionError("trainer not qualified for " + class_name)


def hours_this_week(trainer_id: int) -> float:
    rows = db.fetch("SELECT SUM(minutes) AS m FROM sessions WHERE trainer_id = ?", trainer_id)
    return (rows[0]["m"] or 0) / 60
