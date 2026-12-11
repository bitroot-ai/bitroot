"""Talking to the couriers that carry parcels between depots."""

from __future__ import annotations

import uuid

from . import config

COURIERS = {"swiftpost": "https://api.swiftpost.example", "lanexpress": "https://lx.example"}
SERVICES = {"standard": "ground", "economy": "ground"}
SENT: list[dict] = []


def call(courier: str, path: str, body: dict, idempotency_key: str | None = None) -> dict:
    """POST to a courier (recorded here; the real client is in the ops repo)."""
    request = {"url": COURIERS[courier] + path, "body": body,
               "timeout": int(config.setting("COURIER_TIMEOUT_S")),
               "idempotency_key": idempotency_key}
    SENT.append(request)
    return {"label_id": "L" + uuid.uuid4().hex[:10], "ok": True}


def buy_label(courier: str, parcel: dict, service: str) -> dict:
    key = f"label-{parcel['id']}-{service}"
    return call(courier, "/labels", {"parcel": parcel["id"], "service": SERVICES[service]}, key)
