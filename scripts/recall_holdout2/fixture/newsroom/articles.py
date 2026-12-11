"""Writing and publishing articles."""

from __future__ import annotations

from . import cache, clock, embargo, permissions, revisions, slugs, storage
from .errors import NotFound


def draft(user: dict, section: str, headline: str, body: str) -> dict:
    permissions.require(user, "draft")
    return storage.save(
        "articles",
        {"id": storage.next_id("art"), "section": section, "headline": headline,
         "body": body, "slug": slugs.slugify(headline), "status": "draft",
         "author": user["name"]},
    )


def get(article_id: str) -> dict:
    article = storage.load("articles", article_id)
    if article is None:
        raise NotFound(article_id)
    return article


def publish(user: dict, article_id: str) -> dict:
    permissions.require(user, "publish")
    article = get(article_id)
    article["status"] = "published"
    article["published_at"] = clock.utcnow().isoformat()
    revisions.save(article, user["name"])
    return article


def retract(user: dict, article_id: str, reason: str) -> None:
    permissions.require(user, "retract")
    article = get(article_id)
    article["status"] = "retracted"
    article["retracted_reason"] = reason
    cache.purge(slugs.article_url(article["section"], article["slug"]))


def live(section: str) -> list[dict]:
    return [a for a in storage.select("articles", section=section, status="published")
            if embargo.is_released(a)]
