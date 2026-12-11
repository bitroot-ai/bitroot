"""Scan events: every time a parcel is scanned somewhere."""

from __future__ import annotations

from . import clock, storage


def record(parcel_id: str, event: str, place: str = "depot") -> dict:
    return storage.save("scans", {
        "id": storage.next_id("S"), "parcel": parcel_id, "event": event,
        "place": place, "at": clock.now().isoformat(),
    })


def history(parcel_id: str) -> list[dict]:
    return sorted(storage.select("scans", parcel=parcel_id), key=lambda s: s["at"])
