"""Photos and their licences."""

from __future__ import annotations

from datetime import date

from . import storage


def licence_for(image_id: str) -> dict:
    image = storage.load("images", image_id) or {}
    return {"credit": image.get("credit", ""), "expires": image.get("licence_expires")}


def usable(image_id: str, on: date) -> bool:
    expires = licence_for(image_id)["expires"]
    return expires is None or date.fromisoformat(expires) >= on


def rendition(image_id: str, width: int) -> str:
    return f"https://img.example.org/{image_id}/w{width}.jpg"
