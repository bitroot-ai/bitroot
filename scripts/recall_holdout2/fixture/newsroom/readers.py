"""Reader accounts."""

from __future__ import annotations

from . import storage


def register(email: str, display_name: str) -> dict:
    return storage.save(
        "readers",
        {"id": storage.next_id("rdr"), "email": email.strip().lower(),
         "display_name": display_name.strip(), "subscriber": False},
    )


def get(reader_id: str) -> dict | None:
    return storage.load("readers", reader_id)
