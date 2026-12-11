"""Van deliveries from the depot."""

from datetime import datetime


def dispatch(conn, van: str, orders: list[str]) -> None:
    conn.execute("INSERT INTO runs (van, left_at) VALUES (?, ?)", (van, datetime.now().isoformat()))


def within_radius(distance_km: float) -> bool:
    return distance_km <= 15
