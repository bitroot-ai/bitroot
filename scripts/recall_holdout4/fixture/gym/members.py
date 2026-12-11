"""Members and their contact details."""

from __future__ import annotations

from . import db


def register(name: str, email: str, phone: str | None, birth_date: str) -> int:
    db.execute(
        "INSERT INTO members (name, email, phone, birth_date) VALUES (?, ?, ?, ?)",
        name, email.lower(), phone, birth_date,
    )
    return db.fetch("SELECT last_insert_rowid() AS id")[0]["id"]


def find(member_id: int) -> dict:
    rows = db.fetch("SELECT * FROM members WHERE id = ? AND deleted_at IS NULL", member_id)
    if not rows:
        raise KeyError(member_id)
    return dict(rows[0])


def erase(member_id: int) -> None:
    db.execute("UPDATE members SET deleted_at = CURRENT_TIMESTAMP WHERE id = ?", member_id)
