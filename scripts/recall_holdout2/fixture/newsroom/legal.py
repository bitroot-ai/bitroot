"""Corrections and legal notes on published articles."""

from __future__ import annotations

from . import clock


def add_correction(article: dict, note: str) -> None:
    article.setdefault("corrections", []).append(
        {"note": note, "at": clock.utcnow().isoformat()}
    )
