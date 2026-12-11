"""Page handlers (framework-free)."""

from __future__ import annotations

from . import articles, comments, feeds


def article_page(article_id: str) -> dict:
    """The public page of one article."""
    article = articles.get(article_id)
    return {"article": article, "comments": comments.visible(article_id)}


def section_page(section: str) -> dict:
    """A section front."""
    return {"section": section, "items": feeds.section_feed(section)}
