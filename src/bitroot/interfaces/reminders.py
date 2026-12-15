"""Edit-time reminders: briefed rules repeated right before an edit (ADR 0092).

Agents break rules they were briefed on; the rule is far from the moment of writing.
Before an Edit, Write or MultiEdit (Claude Code ``PreToolUse``), this names the rules
that apply to the file about to change: rules matched by the text being written, then
rules this session's briefings gave that are anchored to code in the same language. Each rule is
reminded at most once per user prompt. Opt-in with ``BITROOT_REMIND=on`` until
measured (REMIND_PLAN.md).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any

from bitroot.config import Settings
from bitroot.domain.errors import BitrootError
from bitroot.domain.memory import Memory, is_rules_file, rule_body
from bitroot.domain.search import ResultKind, memory_query, query_terms
from bitroot.scanner.languages import detect_language

EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit"})
MAX_RULES = 3
MAX_CHARS = 1200
HEADER = "BitRoot reminder before editing {path}: team rules for this change"
SEARCHED = 10  # rules matched against the edit, before the language filter
QUERY_WORDS = 30
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
FAMILIES = {"javascript": "js", "typescript": "js"}


def enabled() -> bool:
    return os.environ.get("BITROOT_REMIND", "").lower() in ("on", "1", "true")


def _family(path: str) -> str:
    language = detect_language(path)
    if language:
        return FAMILIES.get(language, language)
    return PurePosixPath(path).suffix.lower() or "none"


def _reminded_file(settings: Settings, session: str) -> Path:
    key = hashlib.sha256(session.encode()).hexdigest()[:24]
    return settings.home / "hook-sessions" / f"{key}.remind"


def new_prompt(event: dict[str, Any], settings: Settings) -> None:
    """A user prompt starts a new round: every rule may be reminded once again."""
    session = str(event.get("session_id") or "")
    if session:
        _reminded_file(settings, session).unlink(missing_ok=True)


def _load_reminded(settings: Settings, session: str) -> set[str]:
    try:
        data = json.loads(_reminded_file(settings, session).read_text())
    except (OSError, ValueError):
        return set()
    return {str(x) for x in data} if isinstance(data, list) else set()


def _save_reminded(settings: Settings, session: str, ids: set[str]) -> None:
    path = _reminded_file(settings, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(ids)))


def _shared_depth(a: str, b: str) -> int:
    depth = 0
    for x, y in zip(PurePosixPath(a).parts[:-1], PurePosixPath(b).parts[:-1], strict=False):
        if x != y:
            break
        depth += 1
    return depth


def _code_anchors(memory: Memory) -> list[str]:
    return [a.path for a in memory.anchors if a.path and not is_rules_file(a.path)]


def applying(matched: list[Memory], briefed: list[Memory], relative: str) -> list[Memory]:
    """The rules for an edit of ``relative`` (ADR 0092): rules the edit's own text
    matched, in match order, then briefed rules anchored nearest the file. A rule with
    code anchors needs one in the file's language family; a rule with none (about every
    change) needs a match with the edit's text."""
    family = _family(relative)
    out: list[Memory] = []
    seen: set[int] = set()

    def add(memory: Memory) -> None:
        if id(memory) not in seen and memory.title not in {m.title for m in out}:
            seen.add(id(memory))
            out.append(memory)

    for memory in matched:
        code = _code_anchors(memory)
        if not code or any(_family(p) == family for p in code):
            add(memory)
    near: list[tuple[int, str, Memory]] = []
    for memory in briefed:
        same = [p for p in _code_anchors(memory) if _family(p) == family]
        if same:
            depth = max(_shared_depth(p, relative) for p in same)
            near.append((-depth, memory.title, memory))
    for *_, memory in sorted(near, key=lambda item: item[:2]):
        add(memory)
    return out


def edit_query(relative: str, given: dict[str, Any]) -> str:
    """Words to match rules against: the file's folder and name, and the most frequent
    identifiers in the text being written."""
    texts = [str(given.get("new_string") or ""), str(given.get("content") or "")]
    for item in given.get("edits") or []:
        if isinstance(item, dict):
            texts.append(str(item.get("new_string") or ""))
    words = Counter(_WORD.findall("\n".join(texts)))
    parts = [*PurePosixPath(relative).parts[:-1][-2:], PurePosixPath(relative).stem]
    return memory_query(" ".join([*parts, *(w for w, _ in words.most_common(QUERY_WORDS))]))


def render(relative: str, rules: list[Memory]) -> str:
    lines = [HEADER.format(path=relative) + ":"]
    for memory in rules:
        line = f"- {memory.kind.value}: {memory.title}"
        body = rule_body(memory)
        if body:
            line += f" — {body}"
        if len("\n".join([*lines, line])) > MAX_CHARS:
            line = f"- {memory.kind.value}: {memory.title}"
            if len("\n".join([*lines, line])) > MAX_CHARS:
                break
        lines.append(line)
    return "\n".join(lines)


def edit_reminder(event: dict[str, Any], settings: Settings) -> str | None:
    """PreToolUse on an edit: the reminder text, or None to add nothing."""
    if not enabled() or event.get("tool_name") not in EDIT_TOOLS:
        return None
    session = str(event.get("session_id") or "")
    given = event.get("tool_input") or {}
    target = str(given.get("file_path") or "")
    if not session or not target:
        return None
    from bitroot.core import Core
    from bitroot.interfaces.briefing import briefed_rule_ids

    reminded = _load_reminded(settings, session)
    wanted = [i for i in briefed_rule_ids(settings, session) if i not in reminded]
    cwd = Path(str(event.get("cwd") or ".")).expanduser()
    path = Path(target) if Path(target).is_absolute() else cwd / target
    with Core.open(settings) as core:
        try:
            root = core.projects.find_project(cwd).root_path
        except BitrootError:
            return None
        try:
            relative = path.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return None
        briefed: list[Memory] = []
        for memory_id in wanted:
            try:
                briefed.append(core.memory.get(root, memory_id).memory)
            except BitrootError:
                continue  # retracted since it was briefed
        matched: list[Memory] = []
        query = edit_query(relative, given)
        if query_terms(query):
            try:
                hits = core.search.search(root, query, [ResultKind.MEMORY], SEARCHED).hits
            except BitrootError:
                hits = []
            matched = [h.memory for h in hits if h.memory and h.memory.id not in reminded]
    chosen = applying(matched, briefed, relative)[:MAX_RULES]
    if not chosen:
        return None
    _save_reminded(settings, session, reminded | {m.id for m in chosen})
    return render(relative, chosen)
