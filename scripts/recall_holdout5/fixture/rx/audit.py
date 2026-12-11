"""Audit trail of who did what to which record."""

from . import clock, db


def record(actor: str, action: str, subject: str) -> None:
    db.execute(
        "INSERT INTO audit (actor, action, subject, at) VALUES (?, ?, ?, ?)",
        actor, action, subject, clock.now().isoformat(),
    )


def history(subject: str) -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM audit WHERE subject = ? ORDER BY at", subject)]
