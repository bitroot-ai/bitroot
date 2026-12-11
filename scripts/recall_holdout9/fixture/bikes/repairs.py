"""Bikes reported broken and their repair jobs."""


def report_broken(conn, bike_id: str, note: str) -> None:
    conn.execute("INSERT INTO repairs (bike, note) VALUES (?, ?)", (bike_id, note))
