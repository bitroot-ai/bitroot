"""Code-review comments as a learning source (ADR 0098).

What reviewers tell people again and again ("use the shared client here", "don't log
tokens") is team knowledge that never reaches a rules file. This module reads inline
review comments from merged pull requests with the GitHub CLI (`gh`), keeps the ones
that read like guidance, and turns them into candidates. The observe service submits
them as suggestions; a person approves each one, as with every observed suggestion.

Fetching needs `gh` signed in and the network, so it only runs when asked
(`bitroot memory observe --reviews`). Parsing is pure and tested offline.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from bitroot.domain.errors import BitrootError

PRS_SCANNED = 30
MIN_CHARS = 25
MAX_CHARS = 600
# Words that make a comment read like a rule rather than a question or a thank-you.
GUIDANCE = re.compile(
    r"\b(?:always|never|don'?t|do not|avoid|prefer|should(?:n'?t)?|must(?:n'?t)?|"
    r"instead of|please use|we use|use \w+ instead|convention|make sure|"
    r"remember to|not allowed)\b",
    re.IGNORECASE,
)
SKIP = re.compile(r"^\s*(?:nit\b|lgtm|thanks|thank you|\+1|done\b|fixed\b|good catch)", re.I)
BOT = re.compile(r"\[bot\]$|^(?:dependabot|renovate|github-actions|codecov)", re.I)


@dataclass(frozen=True)
class ReviewComment:
    path: str
    body: str
    author: str
    url: str
    pr: int


def is_guidance(comment: ReviewComment) -> bool:
    body = comment.body.strip()
    if BOT.search(comment.author) or SKIP.match(body):
        return False
    if not MIN_CHARS <= len(body) <= MAX_CHARS or "```suggestion" in body:
        return False
    return bool(GUIDANCE.search(body))


def title_of(body: str, limit: int) -> str:
    """The comment's first sentence, on one line, cut to the title limit."""
    text = " ".join(body.split())
    first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0].rstrip(".")
    return first if len(first) <= limit else first[: limit - 1].rstrip() + "…"


def parse_comments(raw: Iterable[dict[str, object]], pr: int) -> list[ReviewComment]:
    out = []
    for item in raw:
        user = item.get("user")
        author = str(user.get("login", "")) if isinstance(user, dict) else ""
        path, body, url = item.get("path"), item.get("body"), item.get("html_url")
        if isinstance(path, str) and isinstance(body, str) and isinstance(url, str):
            out.append(ReviewComment(path, body, author, url, pr))
    return out


def _gh(root: Path, *args: str) -> object:
    if shutil.which("gh") is None:
        raise BitrootError("Reading review comments needs the GitHub CLI (`gh`), signed in.")
    done = subprocess.run(
        ["gh", *args], cwd=root, capture_output=True, text=True, timeout=60, check=False
    )
    if done.returncode != 0:
        raise BitrootError(f"gh failed: {done.stderr.strip() or done.stdout.strip()}")
    return json.loads(done.stdout or "null")


def fetch_review_comments(root: Path, prs: int = PRS_SCANNED) -> list[ReviewComment]:
    """Inline review comments on the repository's most recent merged pull requests."""
    listed = _gh(root, "pr", "list", "--state", "merged", "--limit", str(prs), "--json", "number")
    items = listed if isinstance(listed, list) else []
    numbers = [p["number"] for p in items if isinstance(p, dict)]
    out: list[ReviewComment] = []
    for number in numbers:
        raw = _gh(root, "api", f"repos/{{owner}}/{{repo}}/pulls/{number}/comments?per_page=100")
        if isinstance(raw, list):
            out.extend(parse_comments(raw, int(number)))
    return out
