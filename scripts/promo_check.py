"""Print today's promotion numbers from public APIs (marketing/DAILY.md, step 1).

Site visits are not here: Vercel Web Analytics has no free API, so read them in the
Vercel dashboard (Analytics, filter by `ref`).
"""

from __future__ import annotations

import json
import urllib.request


def get(url: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "bitroot-promo-check"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def safe(label: str, fn) -> None:  # type: ignore[no-untyped-def]
    try:
        print(f"{label}: {fn()}")
    except Exception as e:
        print(f"{label}: unavailable ({e.__class__.__name__})")


def github() -> str:
    r = get("https://api.github.com/repos/bitroot-ai/bitroot")
    assert isinstance(r, dict)
    return (
        f"{r['stargazers_count']} stars, {r['forks_count']} forks, "
        f"{r['open_issues_count']} open issues"
    )


def pypi() -> str:
    r = get("https://pypistats.org/api/packages/bitroot/recent")
    assert isinstance(r, dict)
    d = r["data"]
    return f"{d['last_day']} downloads yesterday, {d['last_week']} last week"


def devto() -> str:
    arts = get("https://dev.to/api/articles?username=bitroot&per_page=30")
    assert isinstance(arts, list)
    return "; ".join(
        f"{a['title'][:40]}…: {a['public_reactions_count']} reactions, "
        f"{a['comments_count']} comments, {a.get('page_views_count', '?')} views"
        for a in arts
    )


def hn() -> str:
    r = get("https://hacker-news.firebaseio.com/v0/user/bitroot_dev.json")
    assert isinstance(r, dict)
    return f"karma {r.get('karma')}, {len(r.get('submitted', []))} items"


def registry() -> str:
    r = get("https://registry.modelcontextprotocol.io/v0/servers?search=bitroot")
    assert isinstance(r, dict)
    return ", ".join(f"{s['server']['name']} {s['server']['version']}" for s in r["servers"])


if __name__ == "__main__":
    safe("GitHub", github)
    safe("PyPI", pypi)
    safe("dev.to", devto)
    safe("HN", hn)
    safe("MCP Registry", registry)
