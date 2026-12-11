"""Class sessions on the timetable."""

from __future__ import annotations

from . import db, trainers


def schedule(studio_id: int, name: str, starts_at: str, capacity: int, trainer_id: int) -> int:
    trainers.require_qualified(trainer_id, name)
    db.execute(
        "INSERT INTO sessions (studio_id, name, starts_at, capacity, trainer_id) "
        "VALUES (?, ?, ?, ?, ?)", studio_id, name, starts_at, capacity, trainer_id,
    )
    return db.fetch("SELECT last_insert_rowid() AS id")[0]["id"]


def get(session_id: int) -> dict:
    return dict(db.fetch("SELECT * FROM sessions WHERE id = ?", session_id)[0])


def cancel(session_id: int) -> None:
    db.execute("UPDATE sessions SET cancelled = 1 WHERE id = ?", session_id)
