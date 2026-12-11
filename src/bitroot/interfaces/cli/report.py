"""`bitroot report`: a tester's report of how BitRoot went for them (ADR 0052).

It is built on this machine from what BitRoot already records: briefings per day and
how long they took, agent sessions, rules by source, agent suggestions, ratings, the
doctor's checks and hook errors. **Counts only**: no paths, project or file names,
prompts, code or rule text, so it can be pasted into a public issue as it is.

Nothing is sent. The report is printed, and ``--open`` opens the tester-report form on
GitHub with it filled in; the tester reads it there and decides whether to submit.
"""

from __future__ import annotations

import platform
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from bitroot import FEEDBACK_URL, __version__
from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.history import Interface
from bitroot.domain.memory import IMPORTED_TAG, SourceType, SuggestionStatus
from bitroot.storage.memory import MemoryFilter

FORM = "tester-report.yml"
WINDOW_DAYS = 14  # the activity the report describes
MAX_URL = 7000  # browsers and GitHub accept longer, but stay well clear

# Agent client names as their MCP clients report them, mapped to the agent's name.
_AGENTS = (
    ("claude", "Claude Code"),
    ("codex", "Codex"),
    ("cursor", "Cursor"),
    ("gemini", "Gemini CLI"),
    ("copilot", "GitHub Copilot"),
    ("vscode", "GitHub Copilot"),
    ("windsurf", "Windsurf"),
    ("opencode", "OpenCode"),
)
# Hook log lines: "2026-12-08T10:11:12 message". Messages are BitRoot's own text, but a
# crash adds a traceback, which can hold paths: only the category is reported.
_LOG_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}:\d{2} (.*)$")
_LOG_KINDS = (
    ("index not refreshed", "index not refreshed before a briefing"),
    ("not recorded in the history", "briefing not recorded (busy)"),
    ("Traceback", "hook crashed"),
)


@dataclass(slots=True)
class TesterReport:
    version: str
    system: str
    window_days: int
    files: int = 0
    languages: dict[str, int] = field(default_factory=dict)
    index_state: str = ""
    doctor: str = ""
    doctor_issues: list[str] = field(default_factory=list)
    agents: dict[str, int] = field(default_factory=dict)  # agent -> MCP sessions
    first_use: date | None = None
    days_used: int = 0  # days with a briefing or a tool call, in the window
    briefings: dict[str, int] = field(default_factory=dict)  # interface -> count, window
    median_ms: int | None = None
    p90_ms: int | None = None
    rules: dict[str, int] = field(default_factory=dict)  # source -> active rules
    suggestions: dict[str, int] = field(default_factory=dict)  # status -> count
    ratings: dict[str, int] = field(default_factory=dict)
    hook_errors: dict[str, int] = field(default_factory=dict)  # category -> count, window


def build(core: Core, path: Path, settings: Settings, now: datetime | None = None) -> TesterReport:
    now = now or datetime.now(UTC)
    since = now - timedelta(days=WINDOW_DAYS)
    report = TesterReport(
        version=__version__,
        system=f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        window_days=WINDOW_DAYS,
    )
    status = core.index.get_status(path)
    report.files = status.file_count
    report.languages = dict(Counter(status.languages).most_common(5))
    report.index_state = status.index_state.value.replace("_", " ")
    doctor = core.doctor.check(path)
    report.doctor = doctor.health.value
    report.doctor_issues = [f.check for f in doctor.findings if f.health.value != "ok"]

    queries = core.history.all_queries(path)
    recent = [q for q in queries if q.created_at >= since]
    if queries:
        report.first_use = min(q.created_at for q in queries).date()
    report.briefings = dict(Counter(q.interface.value for q in recent).most_common())
    days = {q.created_at.date() for q in recent}
    if recent:
        times = sorted(q.duration_ms for q in recent)
        report.median_ms = int(statistics.median(times))
        report.p90_ms = times[min(len(times) - 1, int(len(times) * 0.9))]
    ratings = Counter(q.rating.value for q in queries if q.rating is not None)
    report.ratings = dict(ratings.most_common())

    agents: Counter[str] = Counter()
    for session in core.history.sessions(limit=500):
        if session.interface is Interface.MCP and session.started_at >= since:
            agents[_agent(session.client_name)] += 1
            days.add(session.started_at.date())
    report.agents = dict(agents.most_common())
    report.days_used = len(days)

    rules: Counter[str] = Counter()
    for memory in core.memory.list_memories(path, MemoryFilter()):
        if IMPORTED_TAG in memory.tags:
            rules["imported from rules files"] += 1
        elif memory.provenance.source_type is SourceType.HUMAN:
            rules["added by people"] += 1
        elif memory.provenance.source_type is SourceType.AGENT:
            rules["recorded by agents"] += 1
        else:
            rules["other"] += 1
    report.rules = dict(rules.most_common())
    every = tuple(SuggestionStatus)
    suggestions = Counter(s.status.value for s in core.memory_review.list_suggestions(path, every))
    report.suggestions = dict(suggestions.most_common())
    report.hook_errors = _hook_errors(settings.home / "hook.log", since.date())
    return report


def _agent(client: str | None) -> str:
    name = (client or "").lower()
    return next((agent for key, agent in _AGENTS if key in name), "other MCP client")


def _hook_errors(log: Path, since: date) -> dict[str, int]:
    try:
        lines = log.read_text(errors="replace").splitlines()
    except OSError:
        return {}
    counts: Counter[str] = Counter()
    for line in lines:
        match = _LOG_LINE.match(line)
        if not match or date.fromisoformat(match.group(1)) < since:
            continue
        message = match.group(2)
        kind = next((label for key, label in _LOG_KINDS if key in message), "other hook error")
        counts[kind] += 1
    return dict(counts.most_common())


def _counts(values: dict[str, int]) -> str:
    return ", ".join(f"{k} {v:,}" for k, v in values.items()) or "none"


def render(report: TesterReport) -> str:
    """Markdown for the issue form. Every line is a count or a version."""
    lines = [
        f"- **BitRoot:** {report.version} on {report.system}",
        f"- **Repository:** {report.files:,} indexed file{'' if report.files == 1 else 's'}; "
        f"{_counts(report.languages)}",
        f"- **Index:** {report.index_state}; doctor: {report.doctor}"
        + (f" ({', '.join(report.doctor_issues)})" if report.doctor_issues else ""),
        f"- **Agents connected (MCP sessions, last {report.window_days} days):** "
        f"{_counts(report.agents)}",
        f"- **First used:** {report.first_use.isoformat() if report.first_use else 'never'}; "
        f"**days used in the last {report.window_days}:** {report.days_used}",
        f"- **Briefings and lookups (last {report.window_days} days):** "
        f"{_counts(report.briefings)}",
    ]
    if report.median_ms is not None:
        lines.append(
            f"- **Time per briefing:** median {report.median_ms} ms, p90 {report.p90_ms} ms"
        )
    lines += [
        f"- **Rules:** {_counts(report.rules)}",
        f"- **Agent suggestions:** {_counts(report.suggestions)}",
        f"- **Ratings given (`bitroot history rate`):** {_counts(report.ratings)}",
        f"- **Hook errors (last {report.window_days} days):** {_counts(report.hook_errors)}",
    ]
    return "\n".join(lines)


def issue_url(report: TesterReport) -> str:
    """The tester-report form with the report and version filled in."""
    params = {"template": FORM, "title": f"Tester report: BitRoot {report.version}"}
    query = urlencode({**params, "report": render(report), "version": report.version})
    if len(query) > MAX_URL:  # never cut the report silently: leave it to be pasted
        query = urlencode(params)
    return f"{FEEDBACK_URL}/issues/new?{query}"
