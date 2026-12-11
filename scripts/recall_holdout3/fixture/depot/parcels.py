"""Booking parcels in and looking them up."""

from __future__ import annotations

from . import addresses, clock, customs, permissions, scans, storage, units
from .errors import NotFound, Refused


def create(user: dict, sender: dict, recipient: dict, kg: float, contents: list[dict]) -> dict:
    permissions.require(user, "create_parcel")
    grams = units.kg_to_grams(kg)
    if grams > units.FREIGHT_GRAMS:
        raise Refused("too heavy for parcel service")
    sender, recipient = addresses.normalise(sender), addresses.normalise(recipient)
    parcel = storage.save("parcels", {
        "id": storage.next_id("P"), "sender": sender, "recipient": recipient,
        "grams": grams, "contents": contents, "status": "booked",
        "created_at": clock.now().isoformat(),
    })
    if customs.needs_declaration(sender["country"], recipient["country"]):
        parcel["customs"] = customs.declaration(parcel, contents)
    scans.record(parcel["id"], "booked")
    return parcel


def get(parcel_id: str) -> dict:
    parcel = storage.load("parcels", parcel_id)
    if parcel is None:
        raise NotFound(parcel_id)
    return parcel


def set_status(parcel_id: str, status: str) -> dict:
    parcel = get(parcel_id)
    parcel["status"] = status
    scans.record(parcel_id, status)
    return parcel
