"""Prompt briefings for coding agents, independent of any one agent (ADR 0030, 0031).

An agent adapter (``interfaces/cli/hook.py`` for Claude Code) reads the agent's own
event format, calls :func:`prompt_briefing` and writes the text back in the agent's
format. Everything here is the same for every agent:

- the first real prompt of a session gets a briefing: relevant code (pointers) and
  the team rules that apply;
- later prompts get only rules not given yet, so follow-ups cost almost nothing;
- prompts that are commands (``/…``, ``!…``, ``#…``) or a couple of words get nothing;
- ``BITROOT_HOOK=off`` turns briefings off; outside a registered project there are none.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import BitrootError
from bitroot.domain.history import Interface
from bitroot.domain.memory import FreshnessIssue, Memory, possible_contradictions, rule_body
from bitroot.domain.models import utc_now
from bitroot.domain.relationships import is_test_path
from bitroot.domain.search import ContextMemory, SearchHit
from bitroot.interfaces import handover
from bitroot.services.search import HIGH_TITLE_REASON

MIN_WORDS = 3
MAX_CHARS = 2500
MAX_CODE = 5
# A project with this many rules or fewer gets all of them in the first briefing, the
# matched ones first: they fit, and matching by words misses rules a task needs when
# its prompt uses other words (ADR 0094).
SMALL_RULE_SET = 8
ALL_RULES_REASON = "one of the project's few rules"
TITLE_RESERVE = 90  # room kept for each later rule's title line
STATE_DAYS = 7
HEADER = "BitRoot briefing for this request (from the local index of this repository)."
RULES_TITLE = "Team rules that apply. Follow them; [needs review] may be out of date:"
# Pointers come from word matching and are often wrong (QA2-2, ADR 0105): say so, so the
# agent treats them as hints. The opening words stay; evaluation scripts look for them.
CODE_TITLE = (
    "Code to look at first, matched by words, not checked; often wrong, so verify before"
    " relying on it (path:line symbol):"
)
# Tests that reach the pointed-at code (ADR 0101): in long sessions agents wrote new test
# files and left these failing (docs/benchmarks/session.md).
TESTS_TITLE = "Tests that cover that code; run them, and update them if behaviour changes:"
MAX_TESTS = 3
# The capture prompt (ADR 0060): one line, so agents propose what a task taught them.
CAPTURE = (
    "If you find a non-obvious cause, constraint or workflow, suggest it with "
    "record_engineering_memory, citing the evidence."
)
RULES_HEADER = "BitRoot: team rules that apply to this request (not given earlier):"
# After-edit freshness (ADR 0064): rules whose anchored code changed during the session.
CHANGED_HEADER = (
    "BitRoot: code changed in this session is described by these rules. Check they still "
    "hold; if one does not, suggest a replacement with record_engineering_memory "
    "(supersedes=ID):"
)
MAX_CHANGED = 5
ANCHOR_ISSUES = (FreshnessIssue.ANCHOR_CHANGED, FreshnessIssue.ANCHOR_MISSING)
MAX_CONFLICTS = 3  # pairs named; many alike titles would otherwise crowd out the rules
CONFLICT_TITLE = (
    "These rules may contradict each other; ask which one applies before following either:"
)


def prompt_briefing(
    prompt: str, cwd: Path, session: str, settings: Settings, notes: list[str] | None = None
) -> str | None:
    """What to add to an agent's context for this prompt, or None to add nothing.

    ``session`` is the agent's session id; without one every prompt is a first one.
    """
    if os.environ.get("BITROOT_HOOK", "").lower() in ("off", "0", "false"):
        return None
    prompt = prompt.strip()
    if not prompt or prompt[0] in "/!#" or len(prompt.split()) < MIN_WORDS:
        return None
    with Core.open(settings) as core:
        try:
            root = core.projects.find_project(cwd).root_path
        except BitrootError:
            return None  # not a BitRoot project: stay out of the way
        state = _load_state(settings, session)
        first = not state.briefed
        if core.refresh_before_reading(root) in ("too_large", "busy"):
            log_error(
                settings, "index not refreshed before the briefing (too many changes or busy)"
            )
        package = core.brief(
            root, prompt, Interface.HOOK, max_code=MAX_CODE, max_memories=8, max_related=0
        )
        if package.query_id is None and settings.record_history:
            log_error(settings, "briefing not recorded in the history: BitRoot was busy writing")
        shown = set(state.rules)
        fresh = [item for item in package.memories if item.memory.id not in shown]
        if first:
            fresh += _rest_of_small_set(core.memory.list_memories(root), fresh)
        # Rules already stale when the session began are not this session's doing.
        stale = _anchor_stale(core, root)
        seen = set(state.stale or ())
        baseline = first or state.stale is None
        changed = [] if baseline else [m for m in stale if m.id not in seen]
        state = _State(
            True,
            sorted(shown | {item.memory.id for item in fresh}),
            sorted(seen | {m.id for m in stale}),
        )
        _save_state(settings, session, state)
        waiting = _review_reminder(core, root, settings) if first else None
        tests = _covering_tests(core, root, package.code[:MAX_CODE]) if first else []
        rules = core.memory.list_memories(root) if first else []
    if first:
        text = _first_briefing(package.code, fresh, tests)
        carried = handover.briefing_section(root, settings)  # ADR 0093
        if carried:
            text = f"{text}\n\n{carried}" if text else carried
        if waiting:
            text = f"{text}\n\n{waiting}" if text else waiting
        size = BriefingSize(
            utc_now().isoformat(timespec="seconds"), str(root), session, len(fresh),
            len(rules), len(text or "") // 4,
            sum(len(m.title) + len(m.body) for m in rules) // 4,
        )  # fmt: skip
        try:
            record_size(settings, size)
        except OSError:
            log_error(settings, traceback.format_exc())
        note = savings_note(size)
        if note and notes is not None:
            notes.append(note)
        return text
    lines: list[str] = []
    if fresh:
        lines = [RULES_HEADER, *(_line(item) for item in fresh)]
        lines += _conflict_lines([item.memory for item in fresh])
    if changed:
        lines += ["", CHANGED_HEADER] if lines else [CHANGED_HEADER]
        lines += [f"- {m.id[:8]} {m.kind.value}: {m.title}" for m in changed[:MAX_CHANGED]]
    return _clip("\n".join(lines)) if lines else None


@dataclass(frozen=True)
class BriefingSize:
    """One session's first briefing against all the project's rules, in estimated tokens
    (4 characters a token): context size only, not a whole-session saving (ADR 0083)."""

    at: str
    project: str
    session: str
    briefed: int
    rules: int
    briefing_tokens: int
    rules_tokens: int


SIZES_FILE = "briefing-sizes.jsonl"


def record_size(settings: Settings, size: BriefingSize) -> None:
    path = settings.home / SIZES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dataclasses.asdict(size)) + "\n")


def briefing_sizes(settings: Settings) -> list[BriefingSize]:
    path = settings.home / SIZES_FILE
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(BriefingSize(**json.loads(line)))
        except (ValueError, TypeError):
            continue  # a line from another version, or cut short
    return out


def savings_note(size: BriefingSize) -> str | None:
    """The line shown to the user (ADR 0082), or None when there is nothing to show:
    no rules left out, or a briefing no smaller than all the rules."""
    if os.environ.get("BITROOT_QUIET", "").lower() in ("on", "1", "true"):
        return None
    if size.rules <= size.briefed or size.briefing_tokens >= size.rules_tokens:
        return None
    return (
        f"BitRoot: briefed {size.briefed} of {size.rules} rules for this prompt in "
        f"~{size.briefing_tokens:,} tokens; all {size.rules} would add "
        f"~{size.rules_tokens:,} tokens"
    )


def _review_reminder(core: Core, root: Path, settings: Settings) -> str | None:
    """Once a day per project, tell the user that suggestions wait (capture Part C,
    ADR 0078): listening files them quietly, and nothing reads them until approved."""
    try:
        waiting = len(core.memory_review.list_suggestions(root))
    except BitrootError:
        return None
    if not waiting:
        return None
    day = utc_now().date().isoformat()
    key = hashlib.sha256(str(root).encode()).hexdigest()[:16]
    marker = settings.home / "hook-sessions" / f"reminded-{key}"
    try:
        if marker.exists() and marker.read_text() == day:
            return None
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(day)
    except OSError:
        return None
    noun = "memory waits" if waiting == 1 else "memories wait"
    return (
        f"For the user, mention once: {waiting} suggested {noun} for their review "
        "(rules they stated, or lessons agents reported). Review with `bitroot memory "
        "suggestions`; nothing is used until approved."
    )


def _rest_of_small_set(rules: list[Memory], briefed: list[ContextMemory]) -> list[ContextMemory]:
    """The project's other rules when it has few enough to brief them all (ADR 0094)."""
    if len(rules) > SMALL_RULE_SET:
        return []
    have = {item.memory.id for item in briefed}
    rest = sorted((m for m in rules if m.id not in have), key=lambda m: m.created_at)
    return [ContextMemory(m, ALL_RULES_REASON) for m in rest]


def _anchor_stale(core: Core, root: Path) -> list[Memory]:
    """Active memories whose anchored code changed or disappeared (not merely aged)."""
    return [
        m
        for m in core.memory.list_memories(root, needs_review_only=True)
        if m.freshness is not None and any(f.issue in ANCHOR_ISSUES for f in m.freshness.findings)
    ]


def _conflict_lines(rules: list[Memory]) -> list[str]:
    """Pairs of briefed rules that may contradict each other (ADR 0045)."""
    titles = {m.id: m.title for m in rules}
    pairs = possible_contradictions(rules)[:MAX_CONFLICTS]
    if not pairs:
        return []
    return ["", CONFLICT_TITLE] + [f"! '{titles[o.first]}' / '{titles[o.second]}'" for o in pairs]


def _line(item: ContextMemory) -> str:
    """A rule's line; high-severity rules the ranking could not place get their title
    only (ADR 0044)."""
    return _rule_line(item.memory, with_body=item.reason != HIGH_TITLE_REASON)


def _covering_tests(core: Core, root: Path, code: list[SearchHit]) -> list[str]:
    """Test files that reach the pointed-at symbols: those reaching more of them first,
    then the nearest, at most MAX_TESTS. A failure here never blocks the briefing."""
    reach: dict[str, int] = {}
    near: dict[str, int] = {}
    pointed = {hit.path for hit in code if hit.path}
    for hit in code:
        if not hit.path or is_test_path(hit.path):
            continue
        try:
            result = core.relationships.tests_for(root, root / hit.path, hit.title, limit=10)
        except BitrootError:
            continue
        for path in {e.path for e in result.results} - pointed:
            reach[path] = reach.get(path, 0) + 1
        for entity in result.results:
            near[entity.path] = min(entity.distance, near.get(entity.path, entity.distance))
    return sorted(reach, key=lambda p: (-reach[p], near[p], p))[:MAX_TESTS]


def _first_briefing(
    code: list[SearchHit], rules: list[ContextMemory], tests: list[str] | None = None
) -> str | None:
    """Compact on purpose: it is resent with every turn of the session (ADR 0030).

    Only the rules (the part that changes what the agent does) and a few pointers;
    the agent can ask the MCP tools, or read, for the rest. Within MAX_CHARS the code
    pointers are kept, and rules that do not fit in full are given by title only
    (ADR 0031), so a long rule cannot push later rules out."""
    pointers = _code_lines(code[:MAX_CODE])
    tail = ["", CODE_TITLE, *pointers] if pointers else []
    if pointers and tests:
        tail += [TESTS_TITLE, *(f"- {path}" for path in tests)]
    if not rules and not tail:
        return None
    tail += ["", CAPTURE]
    room = MAX_CHARS - len("\n".join([HEADER, *tail])) - len(RULES_TITLE) - 2
    # Room for the contradiction notes first; only rules that fit are named in them.
    notes = _conflict_lines([item.memory for item in rules])
    room -= len("\n".join(notes)) + (1 if notes else 0)  # and the line break before them
    lines: list[str] = []
    for index, item in enumerate(rules):
        rest = len(rules) - index - 1
        full, short = _line(item), _rule_line(item.memory, with_body=False)
        reserve = rest * TITLE_RESERVE
        if len(full) + 1 + reserve <= room:
            line = full
        elif len(short) + 1 <= room:
            line = short
        else:
            break
        lines.append(line)
        room -= len(line) + 1
    parts = [HEADER]
    if lines:
        parts += ["", RULES_TITLE, *lines]
        parts += _conflict_lines([item.memory for item in rules[: len(lines)]])
    return _clip("\n".join([*parts, *tail]))


def _code_lines(hits: list[SearchHit]) -> list[str]:
    by_path: dict[str, list[str]] = {}
    for hit in hits:
        if hit.path:
            name = hit.title.rsplit("::", 1)[-1]
            by_path.setdefault(hit.path, []).append(f"{hit.start_line} {name}")
    return [f"- {path}:" + ", :".join(items) for path, items in by_path.items()]


def _rule_line(memory: Memory, with_body: bool = True) -> str:
    review = " [needs review]" if memory.freshness and memory.freshness.needs_review else ""
    body = rule_body(memory) if with_body else ""
    kind = f"{memory.kind.value} (high severity)" if memory.high_severity else memory.kind.value
    return f"- {kind}: {memory.title}{review}" + (f" — {body}" if body else "")


def _clip(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[: MAX_CHARS - 40].rsplit("\n", 1)[0] + "\n[… briefing shortened]"


# -- per-session state: which rules this agent session has already been given ---------


@dataclasses.dataclass(slots=True)
class _State:
    briefed: bool = False
    rules: list[str] = dataclasses.field(default_factory=list)
    # Anchor-stale memories already seen; None for a session from before ADR 0064.
    stale: list[str] | None = dataclasses.field(default_factory=list)


def _state_path(settings: Settings, session: str) -> Path:
    key = hashlib.sha256(session.encode()).hexdigest()[:24] if session else "no-session"
    return settings.home / "hook-sessions" / f"{key}.json"


def _load_state(settings: Settings, session: str) -> _State:
    path = _state_path(settings, session)
    if session and path.exists():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, dict):
                rules = [str(r) for r in data.get("rules", []) if isinstance(r, str)]
                stale = (
                    [str(r) for r in data["stale"] if isinstance(r, str)]
                    if isinstance(data.get("stale"), list)
                    else None
                )
                return _State(bool(data.get("briefed")), rules, stale)
        except (OSError, ValueError):
            pass
    return _State()


def briefed_rule_ids(settings: Settings, session: str) -> list[str]:
    """The rules this session's briefings have given so far (for reminders, ADR 0092)."""
    return list(_load_state(settings, session).rules) if session else []


def _save_state(settings: Settings, session: str, state: _State) -> None:
    if not session:
        return  # without a session id every prompt is treated as the first
    path = _state_path(settings, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dataclasses.asdict(state)))
    cutoff = time.time() - STATE_DAYS * 86400
    for old in path.parent.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


def log_error(settings: Settings, message: str) -> None:
    try:
        settings.home.mkdir(parents=True, exist_ok=True)
        with (settings.home / "hook.log").open("a") as log:
            log.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}\n")
    except OSError:
        pass
