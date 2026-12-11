"""Outgoing messages are queued here and sent by the worker."""

from __future__ import annotations

import uuid

from . import db, tz


def enqueue(channel: str, to: str, body: str, send_at: str | None = None) -> str:
    message_id = uuid.uuid4().hex
    db.put(
        "outbox",
        message_id,
        {"channel": channel, "to": to, "body": body, "send_at": send_at or tz.now().isoformat(),
         "sent": False},
    )
    return message_id


def due(at: str) -> list[dict]:
    return [m for m in db.rows("outbox", sent=False) if m["send_at"] <= at]
