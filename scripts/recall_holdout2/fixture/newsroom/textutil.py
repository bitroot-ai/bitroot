"""Cleaning text that comes from outside the newsroom."""

from __future__ import annotations

import html
import re

_TAGS = re.compile(r"<[^>]+>")


def sanitize(text: str, limit: int = 5000) -> str:
    return html.escape(_TAGS.sub("", text)).strip()[:limit]
