"""Rides: unlock, ride, return."""

from bikes.fares import fare_for


def end_ride(conn, ride_id: str, minutes: int) -> int:
    fare = fare_for(minutes)
    conn.execute("UPDATE rides SET fare = ? WHERE id = ?", (fare, ride_id))
    return fare
