"""Fill the tester wall and the "what's lagging" counts on site/testers.html, and the
wall's preview on the home page (ADR 0052).

Reads the public issues of bitroot-ai/bitroot-feedback with `gh` and rewrites the
parts of the page between `<!-- testers:NAME -->` and `<!-- /testers:NAME -->`. Run it
before deploying the site: the page's CSP forbids fetching GitHub from the browser.

Only tester reports labelled `wall`, whose author ticked the consent box, are listed by
name. The lag counts and averages use every tester report, and name nobody.

    uv run python scripts/build_testers.py            # fetch and rewrite the page
    uv run python scripts/build_testers.py --check    # fail if the page is out of date
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from statistics import mean
from typing import Any

REPO = "bitroot-ai/bitroot-feedback"
PAGE = Path(__file__).resolve().parents[1] / "site" / "testers.html"
HOME = PAGE.with_name("index.html")  # the home page carries a preview of the wall
HOME_ROWS = 5
REPORT_LABEL = "tester-report"
WALL_LABEL = "wall"
WEB_LABEL = "web-note"  # filed by the site's /api/note for a tester with no GitHub account
NO_RESPONSE = "_No response_"

# Headings of the tester-report form, as GitHub writes them into the issue body.
H_REPORT = "bitroot report"
H_AGENT = "Agent you used most"
H_LAGGING = "Where did it lag, break or get in the way?"
H_SETUP = "How easy was it to set up? (1 = gave up, 5 = no help needed)"
H_BRIEFING = "How useful were the briefings? (1 = noise, 5 = had what the task needed)"
H_DISAPPOINTED = "How would you feel if you could no longer use BitRoot?"
H_WALL = "Tester wall"
H_NAME = "Your name"
H_COMPANY = "Where you work"
H_ROLE = "Your role"
H_TEAM = "How many developers work in that codebase?"
H_QUOTE = "BitRoot in one line"
NOT_A_PLACE = {"independent", "freelance", "self", "self-employed", "none", "n/a", "-"}
QUOTE_CHARS = 280  # one-liners longer than this are cut at a word
NOTHING = "Nothing, it all worked"

_HEADING = re.compile(r"^### (.+?)\s*$", re.MULTILINE)
_CHECKED = re.compile(r"^- \[[xX]\] (.+?)\s*$", re.MULTILINE)
_FILES = re.compile(r"\*\*Repository:\*\* ([\d,]+) indexed files; ([a-z0-9+#_-]+)", re.IGNORECASE)
_DAYS = re.compile(r"\*\*days used in the last \d+:\*\* (\d+)")


def sections(body: str) -> dict[str, str]:
    """Split an issue-form body into {heading: answer}; empty answers become ""."""
    found = list(_HEADING.finditer(body or ""))
    out: dict[str, str] = {}
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(body)
        text = body[m.end() : end].strip()
        out[m.group(1)] = "" if text == NO_RESPONSE else text
    return out


def _lag_areas(text: str) -> list[str]:
    """Ticked boxes (the full report) or the one dropdown answer (the quick note)."""
    ticked = _CHECKED.findall(text)
    if ticked or "- [" in text:
        return ticked
    return [text] if text and "\n" not in text else []


def _rating(text: str) -> int | None:
    return int(text) if text in {"1", "2", "3", "4", "5"} else None


@dataclass
class Report:
    number: int
    url: str
    author: str
    created: str
    on_wall: bool
    web: bool = False
    agent: str = ""
    lagging: list[str] = field(default_factory=list)
    setup: int | None = None
    briefing: int | None = None
    disappointed: str = ""
    files: int | None = None
    language: str = ""
    days_used: int | None = None
    # Optional and self-reported; shown only for testers on the wall.
    name: str = ""
    company: str = ""
    role: str = ""
    team_size: str = ""
    quote: str = ""


def _one_line(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + "…"


def parse_report(issue: dict[str, Any]) -> Report:
    s = sections(issue.get("body") or "")
    labels = {label["name"] for label in issue.get("labels", [])}
    consent = bool(_CHECKED.search(s.get(H_WALL, "")))
    report = Report(
        number=issue["number"],
        url=issue["url"],
        author=(issue.get("author") or {}).get("login", ""),
        created=issue.get("createdAt", "")[:10],
        on_wall=WALL_LABEL in labels and consent,
        web=WEB_LABEL in labels,
        agent=s.get(H_AGENT, ""),
        lagging=_lag_areas(s.get(H_LAGGING, "")),
        setup=_rating(s.get(H_SETUP, "")),
        briefing=_rating(s.get(H_BRIEFING, "")),
        disappointed=s.get(H_DISAPPOINTED, ""),
        name=_one_line(s.get(H_NAME, "")),
        company=_one_line(s.get(H_COMPANY, "")),
        role=_one_line(s.get(H_ROLE, "")),
        team_size=s.get(H_TEAM, ""),
        quote=_one_line(s.get(H_QUOTE, "").strip('"“” '), QUOTE_CHARS),
    )
    summary = s.get(H_REPORT, "")
    if m := _FILES.search(summary):
        report.files, report.language = int(m.group(1).replace(",", "")), m.group(2)
    if m := _DAYS.search(summary):
        report.days_used = int(m.group(1))
    return report


@dataclass
class Tester:
    login: str
    reports: list[Report]
    issues: int  # bug reports and feedback opened, tester reports not counted


def wall(issues: list[dict[str, Any]]) -> list[Tester]:
    """Consenting testers, ranked by issues reported, then reports, then who came first."""
    reports = [parse_report(i) for i in issues if _is_report(i)]
    listed: dict[str, list[Report]] = {}
    for r in sorted(reports, key=lambda r: r.created):
        # A web note's author is the site's token, not the tester: list it by name only.
        key = f"web:{r.name}" if r.web else r.author
        if r.on_wall and key and key != "web:":
            listed.setdefault(key, []).append(r)
    other = Counter((i.get("author") or {}).get("login", "") for i in issues if not _is_report(i))
    testers = [Tester(login, rs, other[login]) for login, rs in listed.items()]
    return sorted(testers, key=lambda t: (-t.issues, -len(t.reports), t.reports[0].created))


def _is_report(issue: dict[str, Any]) -> bool:
    return any(label["name"] == REPORT_LABEL for label in issue.get("labels", []))


def _handle(login: str) -> str:
    """A GitHub link for the tester, or nothing for a note sent from the site."""
    if login.startswith("web:"):
        return ""
    safe = escape(login)
    return f'<a href="https://github.com/{safe}">@{safe}</a>'


def render_wall(testers: list[Tester]) -> str:
    if not testers:
        return (
            '<p class="empty">No testers on the wall yet. <a href="#report">Be the first</a>.</p>'
        )
    rows = []
    for rank, t in enumerate(testers, 1):
        latest = t.reports[-1]
        repo = (
            f"{latest.files:,} files, {escape(latest.language)}"
            if latest.files is not None
            else "&nbsp;"
        )
        ratings = " · ".join(
            f"{name} {value}/5"
            for name, value in (("setup", latest.setup), ("briefings", latest.briefing))
            if value is not None
        )
        days = f"{latest.days_used}" if latest.days_used is not None else "&ndash;"
        who = f"<b>{escape(latest.name)}</b>" if latest.name else ""
        where = ", ".join(escape(x) for x in (latest.role, latest.company) if x)
        rows.append(
            "        <tr>"
            f"<td>{rank}</td>"
            f'<td class="who">{who}{_handle(t.login)}'
            f"{f'<small>{where}</small>' if where else ''}</td>"
            f"<td>{t.issues}</td>"
            f'<td><a href="{escape(latest.url)}">{len(t.reports)}</a></td>'
            f"<td>{escape(latest.agent) or '&ndash;'}</td>"
            f"<td>{repo}</td>"
            f"<td>{days}</td>"
            f"<td>{ratings or '&ndash;'}</td>"
            "</tr>"
        )
    return (
        '<div class="tablewrap"><table>\n'
        "      <thead><tr><th>#</th><th>Tester</th><th>Issues reported</th><th>Reports</th>"
        "<th>Agent</th><th>Tested on</th><th>Days used</th><th>Ratings</th></tr></thead>\n"
        "      <tbody>\n" + "\n".join(rows) + "\n      </tbody>\n    </table></div>"
    )


def render_voices(testers: list[Tester]) -> str:
    """Where wall testers work, and their one-liners. Empty until someone gives either."""
    companies = sorted(
        {c for t in testers if (c := t.reports[-1].company) and c.lower() not in NOT_A_PLACE}
    )
    quotes = []
    for t in testers:
        r = t.reports[-1]
        if not r.quote:
            continue
        by = escape(r.name or f"@{t.login}")
        where = ", ".join(escape(x) for x in (r.role, r.company) if x)
        quotes.append(
            f"      <figure><blockquote>{escape(r.quote)}</blockquote>"
            f"<figcaption><b>{by}</b>{f' · {where}' if where else ''}</figcaption></figure>"
        )
    parts = []
    if companies:
        chips = "".join(f"<li>{escape(c)}</li>" for c in companies)
        parts.append(f'<p class="k">Tried at</p><ul class="orgs">{chips}</ul>')
    if quotes:
        parts.append('<div class="quotes">\n' + "\n".join(quotes) + "\n    </div>")
    return "\n    ".join(parts) or "<!-- none yet -->"


def render_lagging(issues: list[dict[str, Any]]) -> str:
    reports = [parse_report(i) for i in issues if _is_report(i)]
    if not reports:
        return (
            '<p class="empty">No tester reports yet. Counts appear here as reports come in, '
            "including the stages where nothing went wrong.</p>"
        )
    counts = Counter(area for r in reports for area in r.lagging)
    n = len(reports)
    bars = []
    for area, count in counts.most_common():
        share = round(100 * count / n)
        bars.append(
            f"      <li{' class="ok"' if area == NOTHING else ''}>"
            f"<span>{escape(area)}</span>"
            f'<i style="--w:{share}%"></i><b>{count} of {n}</b></li>'
        )
    setup = [r.setup for r in reports if r.setup is not None]
    briefing = [r.briefing for r in reports if r.briefing is not None]
    answered = [r for r in reports if r.disappointed]
    very = sum(r.disappointed == "Very disappointed" for r in answered)
    stats = [
        f"<div><b>{n}</b><span>tester report{'s' if n != 1 else ''}</span></div>",
        f"<div><b>{mean(setup):.1f}</b><span>average setup rating, of 5</span></div>"
        if setup
        else "",
        f"<div><b>{mean(briefing):.1f}</b><span>average briefing rating, of 5</span></div>"
        if briefing
        else "",
        f"<div><b>{very} of {len(answered)}</b>"
        "<span>would be very disappointed without BitRoot</span></div>"
        if answered
        else "",
    ]
    return (
        '<div class="nums">' + "".join(stats) + "</div>\n"
        '    <ul class="lag">\n' + "\n".join(bars) + "\n    </ul>"
    )


def fill(page: str, name: str, content: str) -> str:
    start, end = f"<!-- testers:{name} -->", f"<!-- /testers:{name} -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.DOTALL)
    if not pattern.search(page):
        raise SystemExit(f"page has no {start} … {end} block")
    return pattern.sub(lambda _: f"{start}\n    {content}\n    {end}", page, count=1)


def render_home(testers: list[Tester], reports: int) -> str:
    """The home page's preview: the top of the wall, open places, and one quote."""
    count = (
        f"{len(testers)} on the wall · {reports} report{'s' if reports != 1 else ''}"
        if testers
        else "First places open"
    )
    if not testers:  # no empty "Your name here" rows: they read as nobody uses it
        return (
            "<h3>Tester wall <small>Opening with the first report</small></h3>\n"
            '      <p class="first">The first developer to send a report goes to the top of '
            "the wall, with their team and a one-line quote.</p>\n"
            '      <a class="all" href="/testers#join">Be the first →</a>'
        )
    rows = []
    for rank, t in enumerate(testers[:HOME_ROWS], 1):
        r = t.reports[-1]
        name = escape(r.name) if r.name else f"@{escape(t.login)}"
        handle = "" if t.login.startswith("web:") else f"@{escape(t.login)}"
        where = escape(r.company) if r.company else handle if r.name else ""
        issues = f"{t.issues} issue{'s' if t.issues != 1 else ''}"
        rows.append(
            f"<li><i>{rank}</i><span>{name}"
            f"{f'<small>{where}</small>' if where else ''}</span><em>{issues}</em></li>"
        )
    for rank in range(len(rows) + 1, HOME_ROWS + 1):
        rows.append(
            f'<li class="open"><i>{rank}</i><span>Your name here<small>and where you work'
            "</small></span><em>Open</em></li>"
        )
    quote = next((t for t in testers if t.reports[-1].quote), None)
    said = ""
    if quote:
        r = quote.reports[-1]
        by = ", ".join(escape(x) for x in (r.name or f"@{quote.login}", r.company) if x)
        said = f"<blockquote>\u201c{escape(r.quote)}\u201d<small>{by}</small></blockquote>"
    return (
        f"<h3>Tester wall <small>{count}</small></h3>\n"
        "      <ol>" + "".join(rows) + "</ol>\n"
        f"      {said}"
        '<a class="all" href="/testers#wall">See the full wall →</a>'
    )


def build(page: str, issues: list[dict[str, Any]]) -> str:
    testers = wall(issues)
    page = fill(page, "voices", render_voices(testers))
    page = fill(page, "wall", render_wall(testers))
    return fill(page, "lagging", render_lagging(issues))


def build_home(page: str, issues: list[dict[str, Any]]) -> str:
    return fill(page, "home", render_home(wall(issues), sum(_is_report(i) for i in issues)))


def fetch() -> list[dict[str, Any]]:
    out = subprocess.run(
        ["gh", "issue", "list", "-R", REPO, "--state", "all", "--limit", "2000",
         "--json", "number,url,author,labels,body,createdAt"],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    issues: list[dict[str, Any]] = json.loads(out)
    # Tests, spam and duplicates are labelled so and left out of the wall and the counts.
    skip = {"invalid", "duplicate", "spam", "not-a-report"}
    return [i for i in issues if not skip & {label["name"] for label in i.get("labels", [])}]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the page is out of date")
    args = parser.parse_args(argv)
    issues = fetch()
    pages = {PAGE: build, HOME: build_home}
    current = {path: path.read_text(encoding="utf-8") for path in pages}
    updated = {path: make(current[path], issues) for path, make in pages.items()}
    reports = sum(_is_report(i) for i in issues)
    if args.check:
        stale = [path.name for path in pages if updated[path] != current[path]]
        if stale:
            print(f"{', '.join(stale)} out of date: run scripts/build_testers.py")
            return 1
        print(f"site/testers.html and site/index.html are current ({reports} tester reports)")
        return 0
    for path, text in updated.items():
        path.write_text(text, encoding="utf-8")
    print(
        f"Wrote {PAGE.name} and {HOME.name}: {len(wall(issues))} on the wall, "
        f"{reports} tester reports"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
