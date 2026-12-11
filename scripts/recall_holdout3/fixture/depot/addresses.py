"""Cleaning up addresses before they are stored."""

from __future__ import annotations


def normalise(address: dict) -> dict:
    out = {k: str(v).strip() for k, v in address.items()}
    out["country"] = out.get("country", "").upper()
    out["postcode"] = out.get("postcode", "").replace(" ", "").upper()
    return out
