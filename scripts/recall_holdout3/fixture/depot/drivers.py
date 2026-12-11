"""Drivers and their documents."""

from __future__ import annotations

from . import clock, permissions, storage
from .errors import NotFound


def onboard(user: dict, name: str, licence_number: str, phone: str) -> dict:
    permissions.require(user, "assign_driver")
    return storage.save("drivers", {
        "id": storage.next_id("D"), "name": name, "licence_number": licence_number,
        "licence_checked": False, "phone": phone, "joined": clock.now().date().isoformat(),
    })


def get(driver_id: str) -> dict:
    driver = storage.load("drivers", driver_id)
    if driver is None:
        raise NotFound(driver_id)
    return driver
