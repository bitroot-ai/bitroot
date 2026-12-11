"""Who changed what by hand."""

from __future__ import annotations

from . import clock, storage


def record(user: dict, subject: str, change: str) -> dict:
    return storage.save("audit", {"id": storage.next_id("A"), "user": user["name"],
                                  "subject": subject, "change": change,
                                  "at": clock.now().isoformat()})
