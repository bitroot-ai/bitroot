"""Messages to recipients about their parcels."""

from __future__ import annotations

from . import clock, config, storage

TEMPLATES = {
    "booked": "Your parcel {id} is on its way to our depot.",
    "delivered": "Your parcel {id} was delivered.",
}
QUIET_START, QUIET_END = 21, 8  # recipient's local hour


def send(parcel: dict, template: str) -> dict | None:
    recipient = parcel["recipient"]
    channel = recipient.get("prefers", "email")
    return storage.save("messages", {
        "id": storage.next_id("M"), "parcel": parcel["id"], "channel": channel,
        "sender": config.setting("SMS_SENDER"),
        "text": TEMPLATES[template].format(id=parcel["id"]),
        "queued_at": clock.now().isoformat(),
    })
