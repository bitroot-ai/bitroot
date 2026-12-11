"""Shipping labels."""

from __future__ import annotations

from . import carriers, hazmat, parcels, permissions
from .errors import Refused


def print_label(user: dict, parcel_id: str, courier: str, service: str = "standard") -> dict:
    permissions.require(user, "print_label")
    parcel = parcels.get(parcel_id)
    if carriers.SERVICES[service] not in hazmat.allowed_services(parcel["contents"]):
        raise Refused("this service cannot carry the parcel's contents")
    label = carriers.buy_label(courier, parcel, service)
    parcel["label"] = label["label_id"]
    return {"label": label["label_id"], "format": "pdf-4x6",
            "hazard": sorted(hazmat.classify(parcel["contents"]))}
