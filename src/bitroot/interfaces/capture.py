"""Ask the agent, once at the end of an editing session, what it learned (capture Part A).

Design: ``docs/CAPTURE_DESIGN.md``. When an agent is about to stop, its ``Stop`` hook
calls :func:`capture_prompt`; a returned text makes the agent continue with it as its
next instruction. It asks only when the session edited files, has not suggested a
memory yet, and was not asked before. Suggestions still wait for a person (ADR 0034).

By default (ADR 0077) BitRoot listens: rules the user states in a prompt are filed as
suggestions, with no model call (ADR 0076). ``BITROOT_CAPTURE=off`` turns capture off;
``BITROOT_CAPTURE=ask`` asks the agent at Stop instead. Since ADR 0075 the agent
answers in its reply, not with a tool call: one extra model call instead of two. On
the second stop the hook reads the LESSON lines from the agent's last message and
files each as a suggestion.
``BITROOT_CAPTURE=ask-tool`` keeps the ADR 0068 tool-call ask for comparison.
``BITROOT_CAPTURE=ask-struggle`` listens, and asks at Stop only when the session failed
at a command and later got the same tool to work (ADR 0103).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import replace
from pathlib import Path

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import BitrootError
from bitroot.domain.memory import (
    MemoryKind,
    Provenance,
    SourceType,
    SuggestionStatus,
    parse_evidence,
)
from bitroot.interfaces.notice import session_rows, struggled
from bitroot.services.memory import AnchorSpec, NewMemory

EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
RECORD_TOOL_SUFFIX = "record_engineering_memory"

CAPTURE_PROMPT = (
    "Before you finish: did this task show anything a teammate or another agent would "
    "need next time and could not see from the code (a constraint, a cause, a workflow, "
    "a command, a rule you were told)? If so, suggest up to 3 with "
    "record_engineering_memory, each citing its evidence (a file or commit). If not, "
    "reply 'nothing to record'. A person reviews every suggestion."
)


REPLY_PROMPT = (
    "Before you finish, reply without using tools: what did this task show that a "
    "teammate or agent would need next time and could not see from the code? Up to 3 "
    "lines, each exactly\nLESSON: kind | title | why, one sentence | evidence file\n"
    "kind is constraint, decision, convention, bug, fix or instruction. If nothing, "
    "reply LESSON: none. A person reviews every line."
)
LESSON_LINE = re.compile(r"^\s*[-*]?\s*LESSON:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
KINDS = {k.value for k in MemoryKind} - {"note"}
AUTHOR = "claude-code"


def mode() -> str:
    return os.environ.get("BITROOT_CAPTURE", "").lower() or "listen"


# Listen mode (ADR 0076): rules the user states in a prompt are filed as suggestions,
# with no model call. A sentence qualifies when it says what must or must not happen
# and is phrased as a standing rule, not as part of this one task.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_RULE = re.compile(
    r"\b(must|must not|never|always|do not|don't|should not|shouldn't|needs? to|has to|"
    r"have to)\b",
    re.IGNORECASE,
)
_STANDING = re.compile(
    r"\b(every|all|any|each|always|never|whenever|no|our|we|this (project|codebase|repo)|"
    r"in this (project|codebase|repo)|rule|convention|remember)\b",
    re.IGNORECASE,
)
_PATH = re.compile(r"[\w./-]+\.[A-Za-z]{1,5}\b")
LISTEN_AUTHOR = "bitroot"


def rule_sentences(prompt: str) -> list[str]:
    """The prompt's sentences that state a standing rule, at most 3."""
    found: list[str] = []
    for part in _SENTENCE_END.split(prompt or ""):
        sentence = " ".join(part.split()).strip()
        if len(sentence) < 20 or not _RULE.search(sentence) or not _STANDING.search(sentence):
            continue
        found.append(sentence)
        if len(found) == 3:
            break
    return found


def listen(prompt: str, cwd: Path, session: str, settings: Settings) -> int:
    """File the standing rules stated in this prompt as suggestions a person reviews
    (ADR 0034), anchored to the files they name. No model is used. Returns how many."""
    if mode() not in ("listen", "notice", "ask-struggle"):
        return 0
    sentences = rule_sentences(prompt)
    if not sentences:
        return 0
    filed = 0
    with Core.open(settings) as core:
        try:
            root = core.projects.find_project(cwd).root_path
        except BitrootError:
            return 0
        # A rule said again is not filed again, whether it waits, was approved or rejected.
        seen = {
            " ".join(s.body.split())
            for s in core.memory_review.list_suggestions(cwd, tuple(SuggestionStatus))
        }
        for sentence in sentences:
            if sentence in seen:
                continue
            paths = [p for p in (_evidence_path(root, raw) for raw in _PATH.findall(sentence)) if p]
            kind = (
                MemoryKind.CONSTRAINT
                if re.search(r"\b(must|never|always)\b", sentence, re.I)
                else MemoryKind.INSTRUCTION
            )
            title = sentence.split(",")[0].split(" because ")[0].rstrip(".")[:200]
            new = NewMemory(
                kind=kind,
                title=title if len(title) >= 20 else sentence[:200],
                body=sentence,
                provenance=Provenance(
                    SourceType.SYSTEM, LISTEN_AUTHOR, f"stated in a prompt, session {session[:8]}"
                ),
                anchors=[AnchorSpec(p) for p in paths[:3]],
                evidence=[parse_evidence(f"file:{p.relative_to(root)}") for p in paths[:3]],
            )
            try:
                core.memory_review.submit(root, new)
            except BitrootError:
                # A named file not indexed yet (just created, or excluded) must not cost
                # the rule: file it without anchors instead.
                try:
                    core.memory_review.submit(root, replace(new, anchors=[], evidence=[]))
                except BitrootError:
                    continue
            filed += 1
    return filed


def enabled() -> bool:
    return mode() in ("ask", "ask-tool", "ask-struggle")


def logs_commands() -> bool:
    """Whether the PostToolUse hook keeps the session's command log."""
    return mode() in ("notice", "ask-struggle")


def capture_prompt(
    transcript: Path | None, cwd: Path, session: str, stop_active: bool, settings: Settings
) -> str | None:
    """The capture question for this stop, or None to let the agent stop."""
    if not enabled() or stop_active or not session:
        return None
    marker = _marker(settings, session)
    if marker.exists():
        return None
    found = _session_tools(transcript) if transcript is not None else None
    # No transcript (e.g. Claude Code's --no-session-persistence): uncommitted changes
    # in the working tree stand in for "edited", as no suggestion can be seen.
    edited, recorded = found if found is not None else (_tree_changed(cwd), False)
    if not edited or recorded:
        return None
    if mode() == "ask-struggle" and not struggled(session_rows(settings, session)):
        return None  # an easy session: asking would only cost tokens
    with Core.open(settings) as core:
        try:
            core.projects.find_project(cwd)
        except BitrootError:
            return None
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("asked")
    return CAPTURE_PROMPT if mode() == "ask-tool" else REPLY_PROMPT


def parse_lessons(text: str) -> list[tuple[MemoryKind, str, str, str | None]]:
    """(kind, title, body, evidence path) for each well-formed LESSON line, at most 3."""
    out: list[tuple[MemoryKind, str, str, str | None]] = []
    for m in LESSON_LINE.finditer(text or ""):
        parts = [p.strip().strip("`") for p in m.group(1).split("|")]
        if len(parts) < 3 or parts[0].lower() not in KINDS:
            continue
        title, body = parts[1][:200], parts[2][:2000]
        if len(title) < 3 or not body:
            continue
        evidence = parts[3] if len(parts) > 3 and parts[3] else None
        out.append((MemoryKind(parts[0].lower()), title, body, evidence))
        if len(out) == 3:
            break
    return out


def record_reply(message: str, cwd: Path, session: str, settings: Settings) -> int:
    """On the stop after the ask, file the reply's LESSON lines as suggestions a person
    reviews (ADR 0034). Returns how many were filed. Runs once per session."""
    if mode() not in ("ask", "ask-struggle") or not session:
        return 0
    marker = _marker(settings, session)
    if not marker.exists() or marker.read_text() != "asked":
        return 0
    marker.write_text("answered")
    lessons = parse_lessons(message)
    if not lessons:
        return 0
    filed = 0
    with Core.open(settings) as core:
        try:
            root = core.projects.find_project(cwd).root_path
        except BitrootError:
            return 0
        for kind, title, body, evidence in lessons:
            path = _evidence_path(root, evidence)
            new = NewMemory(
                kind=kind,
                title=title,
                body=body,
                provenance=Provenance(
                    SourceType.AGENT, AUTHOR, f"stop hook, session {session[:8]}"
                ),
                anchors=[AnchorSpec(path)] if path else [],
                evidence=[parse_evidence(f"file:{path.relative_to(root)}")] if path else [],
            )
            try:
                core.memory_review.submit(root, new)
            except BitrootError:
                continue
            filed += 1
    return filed


def _evidence_path(root: Path, evidence: str | None) -> Path | None:
    """The evidence as a file inside the project, if it names one."""
    if not evidence:
        return None
    raw = evidence.split(":")[0].split("#")[0].strip()
    if not raw:
        return None
    candidate = (root / raw).resolve() if not Path(raw).is_absolute() else Path(raw).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _marker(settings: Settings, session: str) -> Path:
    key = hashlib.sha256(session.encode()).hexdigest()[:24]
    return settings.home / "hook-sessions" / f"{key}.capture"


def _tree_changed(cwd: Path) -> bool:
    try:
        done = subprocess.run(
            ["git", "status", "--porcelain"], cwd=cwd, capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0 and bool(done.stdout.strip())


def _session_tools(transcript: Path) -> tuple[bool, bool] | None:
    """(did the session edit a file, did it suggest a memory), from its transcript;
    None when the transcript cannot be read."""
    edited = recorded = False
    try:
        lines = transcript.read_text(errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = str(block.get("name", ""))
                edited = edited or name in EDIT_TOOLS
                recorded = recorded or name.endswith(RECORD_TOOL_SUFFIX)
    return edited, recorded
