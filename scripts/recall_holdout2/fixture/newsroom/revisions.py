"""History of published articles."""

from __future__ import annotations

from . import clock, storage


def save(article: dict, editor: str) -> dict:
    return storage.save(
        "revisions",
        {"id": storage.next_id("rev"), "article_id": article["id"], "editor": editor,
         "headline": article["headline"], "body": article["body"],
         "at": clock.utcnow().isoformat()},
    )


def history(article_id: str) -> list[dict]:
    return sorted(storage.select("revisions", article_id=article_id), key=lambda r: r["at"])
