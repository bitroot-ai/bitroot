"""Dangerous goods: what may travel how."""

from __future__ import annotations

CLASSES = {"lithium_battery": "UN3481", "aerosol": "UN1950", "perfume": "UN1266"}


def classify(contents: list[dict]) -> set[str]:
    return {CLASSES[c["kind"]] for c in contents if c.get("kind") in CLASSES}


def allowed_services(contents: list[dict]) -> set[str]:
    if "UN3481" in classify(contents):
        return {"ground"}
    return {"ground", "air"}
