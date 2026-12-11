"""HTTP handlers (framework-free): parse, call a module, shape the answer."""

from __future__ import annotations

from . import labels, parcels, returns, routes, scans


def track(parcel_id: str) -> dict:
    """Public tracking page data."""
    parcel = parcels.get(parcel_id)
    phone = parcel["recipient"].get("phone", "")
    return {"id": parcel["id"], "status": parcel["status"],
            "phone": "*" * max(len(phone) - 3, 0) + phone[-3:],
            "history": scans.history(parcel_id)}


def post_label(user: dict, body: dict) -> dict:
    return labels.print_label(user, body["parcel"], body["courier"], body.get("service", "standard"))


def post_return(user: dict, body: dict) -> dict:
    return returns.open_return(user, body["parcel"], body["reason"], body.get("faulty", False))


def post_route(user: dict, body: dict) -> dict:
    return routes.plan(user, body["driver"], body["parcels"])
