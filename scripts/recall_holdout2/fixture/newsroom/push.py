"""Push alerts to the mobile app."""

from __future__ import annotations

from . import clock, storage


def sent_today(reader_id: str) -> int:
    today = clock.utcnow().date().isoformat()
    return len([p for p in storage.select("push_log", reader_id=reader_id)
                if p["at"][:10] == today])
