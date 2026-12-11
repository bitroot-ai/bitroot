"""Weights and sizes."""

from __future__ import annotations

FREIGHT_GRAMS = 30_000


def kg_to_grams(kg: float) -> int:
    return round(kg * 1000)
