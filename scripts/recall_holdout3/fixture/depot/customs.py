"""Customs papers for parcels that cross a customs border."""

from __future__ import annotations

EU = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU",
      "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}


def needs_declaration(origin: str, destination: str) -> bool:
    return (origin in EU) != (destination in EU) or (origin not in EU and destination not in EU)


def declaration(parcel: dict, contents: list[dict]) -> dict:
    """The CN23 form: one line per item with its HS code, value and weight."""
    return {"parcel": parcel["id"], "lines": [
        {"hs_code": c["hs_code"], "value_cents": c["value_cents"], "grams": c["grams"]}
        for c in contents
    ]}
