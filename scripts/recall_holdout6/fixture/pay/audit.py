"""Who changed what, and when."""

from . import clock, db


def record(actor: str, action: str, subject: str) -> None:
    db.execute("INSERT INTO audit (actor, action, subject, at) VALUES (?, ?, ?, ?)",
               actor, action, subject, clock.now().isoformat())
