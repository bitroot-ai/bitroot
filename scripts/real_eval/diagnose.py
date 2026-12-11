"""Why a checked rule was or was not in Bitroot's first briefing (FULL_PLAN.md).

Run on the prepared Bitroot home before the agent starts, so the index is the one the
agent's hook reads. It calls the same ranking (SearchService.context) without
recording anything, once as the hook does and three more times with one limit lifted
each time, and gives each checked rule the first stage that drops it:

- ``indexing``: the rule's anchor file is not in the index (setup kept it unanchored).
- ``not a candidate``: no text match with the task and no anchor on a file the task's
  code search reached (or that this code imports). Lifting every limit does not add it.
- ``below floor``: it scores, but under MEMORY_FLOOR.
- ``per-file cap``: it passes the floor but MEMORIES_PER_FILE rules on its file rank
  higher.
- ``truncation``: it would be in the briefing with more than 8 slots (its rank is
  recorded).
- ``in briefing``.

The briefing text itself can also be shortened (the hook clips it); the runner records
which rules the agent actually received from the transcript, so a rule ranked in but
not received shows up there. No ranking constant is changed except inside this
function, and they are restored afterwards.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SLOTS = 8  # the hook's max_memories
MAX_CODE = 5  # the hook's max_code
UNLIMITED = 10_000


@contextmanager
def _limits(**values: float) -> Iterator[None]:
    from bitroot.services import search

    old = {k: getattr(search, k) for k in values}
    for k, v in values.items():
        setattr(search, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(search, k, v)


def _ranked(core: Any, tree: Path, prompt: str, limit: int) -> list[str]:
    package = core.search.context(tree, prompt, max_code=MAX_CODE, max_memories=limit,
                                  max_related=0)  # fmt: skip
    return [item.memory.title for item in package.memories]


def diagnose(
    home: Path, tree: Path, prompt: str, rules: dict[str, str], unanchored: set[str]
) -> dict[str, dict[str, Any]]:
    """For each checked rule (id -> title): its stage and, when ranked, its rank.

    ``unanchored`` holds the ids whose anchors setup could not index."""
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.services import search

    with Core.open(Settings(home=home)) as core:
        briefing = _ranked(core, tree, prompt, SLOTS)
        everything = []
        with _limits(MEMORY_FLOOR=0.0, MEMORIES_PER_FILE=UNLIMITED):
            everything = _ranked(core, tree, prompt, UNLIMITED)
        with _limits(MEMORIES_PER_FILE=UNLIMITED):
            above_floor = _ranked(core, tree, prompt, UNLIMITED)
        capped = _ranked(core, tree, prompt, UNLIMITED)
    out: dict[str, dict[str, Any]] = {}
    for rule_id, title in rules.items():
        rank = capped.index(title) + 1 if title in capped else None
        if title in briefing:
            stage = "in briefing"
        elif rule_id in unanchored and title not in everything:
            stage = "indexing"
        elif title not in everything:
            stage = "not a candidate"
        elif title not in above_floor:
            stage = "below floor"
        elif title not in capped:
            stage = "per-file cap"
        else:
            stage = "truncation"
        out[rule_id] = {"stage": stage, "rank": rank}
    out["_meta"] = {"briefing_rules": len(briefing), "candidates": len(everything),
                    "floor": search.MEMORY_FLOOR, "per_file": search.MEMORIES_PER_FILE}  # fmt: skip
    return out


def received_titles(log: Path) -> tuple[list[str], int]:
    """Rule titles in the briefing the agent's hook returned, and its size in characters,
    from a Claude Code stream-json transcript (hook events included)."""
    import json

    from recall_eval import shown_titles

    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("subtype") != "hook_response":
            continue
        try:
            output = json.loads(event.get("output") or "{}")
        except json.JSONDecodeError:
            continue
        text = output.get("hookSpecificOutput", {}).get("additionalContext", "")
        if text:
            return shown_titles(text), len(text)
    return [], 0
