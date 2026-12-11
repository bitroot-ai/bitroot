"""The CDN in front of the public site."""

from __future__ import annotations

PURGED: list[str] = []


def purge(url: str) -> None:
    """Ask the CDN to drop its copy of a page (it keeps pages for a day otherwise)."""
    PURGED.append(url)
