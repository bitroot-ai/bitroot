"""Page-view counts."""

from __future__ import annotations

from collections import Counter

VIEWS: Counter[str] = Counter()


def record_view(article_id: str) -> None:
    VIEWS[article_id] += 1


def most_read(limit: int = 10) -> list[str]:
    return [article_id for article_id, _ in VIEWS.most_common(limit)]
