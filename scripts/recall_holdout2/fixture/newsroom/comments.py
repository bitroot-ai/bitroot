"""Reader comments."""

from __future__ import annotations

from . import clock, storage, textutil


def post(reader_id: str, article_id: str, text: str) -> dict:
    approved = len(storage.select("comments", reader_id=reader_id, state="approved"))
    return storage.save(
        "comments",
        {"id": storage.next_id("com"), "reader_id": reader_id, "article_id": article_id,
         "text": textutil.sanitize(text, 2000),
         "state": "approved" if approved >= 3 else "pending",
         "at": clock.utcnow().isoformat()},
    )


def visible(article_id: str) -> list[dict]:
    return storage.select("comments", article_id=article_id, state="approved")
