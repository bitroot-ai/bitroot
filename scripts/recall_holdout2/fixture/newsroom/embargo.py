"""Embargoes: articles that go live at a set time."""

from __future__ import annotations

from datetime import datetime

from . import clock


def is_released(article: dict) -> bool:
    release = article.get("release_at")
    return release is None or datetime.fromisoformat(release) <= clock.utcnow()


def set_release(article: dict, release_at: datetime) -> None:
    if release_at.tzinfo is None:
        raise ValueError("release_at must be timezone-aware")
    article["release_at"] = release_at.isoformat()
