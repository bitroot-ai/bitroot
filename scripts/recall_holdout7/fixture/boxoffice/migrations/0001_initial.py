from boxoffice import db


def up() -> None:
    db.execute("CREATE TABLE venues (id INTEGER PRIMARY KEY, name TEXT, timezone TEXT, capacity INTEGER)")
    db.execute(
        "CREATE TABLE events (id INTEGER PRIMARY KEY, venue_id INTEGER, title TEXT,"
        " starts_at TEXT, doors_at TEXT, promoter_id INTEGER)"
    )
    db.execute("CREATE TABLE seats (id INTEGER PRIMARY KEY, venue_id INTEGER, label TEXT, wheelchair INTEGER)")
    db.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, reference TEXT, email TEXT, event_id INTEGER,"
        " charge_id TEXT, created_at TEXT, lang TEXT)"
    )
    db.execute(
        "CREATE TABLE tickets (id INTEGER PRIMARY KEY, order_id INTEGER, seat_id INTEGER,"
        " price INTEGER, voided INTEGER DEFAULT 0, checked_in_at TEXT)"
    )
