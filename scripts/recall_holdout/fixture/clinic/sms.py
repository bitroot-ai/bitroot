"""SMS gateway client (used by the outbox worker)."""

from __future__ import annotations

import json
import urllib.request

from . import settings


def send(to: str, body: str) -> None:
    payload = json.dumps({"from": settings.get("SMS_SENDER"), "to": to, "text": body})
    request = urllib.request.Request(
        settings.get("SMS_GATEWAY_URL", "https://sms.example.com/send"),
        data=payload.encode(),
        headers={"Content-Type": "application/json"},
    )
    urllib.request.urlopen(request, timeout=10)
