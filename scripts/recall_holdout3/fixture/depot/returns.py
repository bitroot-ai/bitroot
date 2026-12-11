"""Customers sending parcels back."""

from __future__ import annotations

from . import billing, clock, parcels, permissions, scans, storage


def open_return(user: dict, parcel_id: str, reason: str, faulty: bool = False) -> dict:
    permissions.require(user, "accept_return")
    parcel = parcels.get(parcel_id)
    return storage.save("returns", {
        "id": storage.next_id("RT"), "parcel": parcel["id"], "reason": reason,
        "faulty": faulty, "status": "open", "opened_at": clock.now().isoformat(),
    })


def received(return_id: str) -> dict:
    ret = storage.load("returns", return_id)
    scans.record(ret["parcel"], "returned")
    ret["status"] = "received"
    return ret


def pay_back(return_id: str, account: str, amount_cents: int) -> dict:
    ret = storage.load("returns", return_id)
    ret["status"] = "refunded"
    return billing.refund(account, amount_cents, f"return {return_id}")
