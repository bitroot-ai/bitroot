"""Scanning tickets at the door."""

from . import clock, db, tickets


def scan(code: str) -> dict:
    ticket_id, sig = code.split(":")
    if sig != tickets.signature(int(ticket_id)):
        return {"ok": False, "reason": "not one of ours"}
    row = dict(db.fetch("SELECT * FROM tickets WHERE id = ?", int(ticket_id))[0])
    if row["voided"]:
        return {"ok": False, "reason": "refunded"}
    if row["checked_in_at"]:
        return {"ok": False, "reason": "already scanned", "at": row["checked_in_at"]}
    db.execute("UPDATE tickets SET checked_in_at = ? WHERE id = ?", clock.now().isoformat(), int(ticket_id))
    return {"ok": True}
