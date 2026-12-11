"""RSS feeds per section."""

from __future__ import annotations

from . import articles, slugs


def section_feed(section: str) -> list[dict]:
    return [{"title": a["headline"], "link": slugs.article_url(section, a["slug"])}
            for a in articles.live(section)]
