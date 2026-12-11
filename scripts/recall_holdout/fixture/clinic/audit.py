"""Audit trail of changes to patient records."""

from __future__ import annotations

import uuid

from . import db, tz


def record(actor: str, action: str, patient_id: str, detail: str = "") -> None:
    entry_id = uuid.uuid4().hex
    db.put(
        "audit",
        entry_id,
        {"actor": actor, "action": action, "patient_id": patient_id, "detail": detail,
         "at": tz.now().isoformat()},
    )


def history(patient_id: str) -> list[dict]:
    return sorted(db.rows("audit", patient_id=patient_id), key=lambda e: e["at"])
