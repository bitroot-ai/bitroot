"""URL slugs for articles."""

from __future__ import annotations

import re
import unicodedata


def slugify(title: str) -> str:
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:80]


def article_url(section: str, slug: str) -> str:
    return f"https://news.example.org/{section}/{slug}"
