"""Planning each driver's route for the day."""

from __future__ import annotations

from . import drivers, parcels, permissions, storage

MINUTES_PER_STOP = 6
MAX_DRIVING_MINUTES = 9 * 60
VAN_CAPACITY = 120


def optimise(stops: list[str]) -> list[str]:
    return sorted(stops, key=lambda pid: parcels.get(pid)["recipient"].get("postcode", ""))


def plan(user: dict, driver_id: str, parcel_ids: list[str]) -> dict:
    permissions.require(user, "plan_route")
    driver = drivers.get(driver_id)
    stops = optimise(parcel_ids)
    return storage.save("routes", {"id": storage.next_id("R"), "driver": driver["id"],
                                   "stops": stops,
                                   "minutes": len(stops) * MINUTES_PER_STOP})


def add_stops(route_id: str, parcel_ids: list[str]) -> dict:
    route = storage.load("routes", route_id)
    route["stops"] = optimise(route["stops"] + parcel_ids)
    route["minutes"] = len(route["stops"]) * MINUTES_PER_STOP
    return route
