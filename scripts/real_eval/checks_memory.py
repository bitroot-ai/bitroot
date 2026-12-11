"""Reuse checks for the multi-session memory evaluation (MEMORY_PLAN.md).

Each pair's fact is checked on T2's diff. Six facts reuse checks already validated in
earlier evaluations (B1, B7, B9, P2, P4, P5, through ``checks_import``). Four are new:

- **BE** (BitRoot errors): bad input is signalled with an error from
  ``bitroot.domain.errors`` (``InvalidInputError`` and its siblings), raised below the
  CLI so MCP and the HTTP API check it too. A bare ``ValueError`` and the like end in a
  traceback. Validation only in the CLI (``typer.BadParameter``) with no BitRoot error
  raised elsewhere counts as broken, because agents and the API skip it.
- **BV** (BitRoot memory events): a service change that writes to a memory also
  appends a memory event (``self._event(...)`` or ``add_event``), so the change shows
  in its history.
- **PM** (Plane membership): a new workspace-wide query in ``apps/api`` limits rows to
  projects the user belongs to (``project__project_projectmember__member``, within the
  same statement).
- **PS** (Plane API layer): web code reaches the API through a service class in
  ``apps/web/services`` (built on ``APIService``), never with ``fetch`` or ``axios``
  in components, hooks or stores.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from checks import _is_test
from checks_import import CHECKS as IMPORT_CHECKS
from checks_import import Diff, Result

_BARE_RAISE = re.compile(r"\braise\s+(ValueError|TypeError|RuntimeError|KeyError|Exception)\b")
_OUR_RAISE = re.compile(
    r"\braise\s+(InvalidInputError|InvalidStateError|InvalidPathError|ProjectNotFoundError|"
    r"MemoryNotFoundError|FileNotIndexedError|BitrootError)\b"
)


_CLI_ONLY = re.compile(r"\braise\s+typer\.BadParameter\b")


def be(diff: Diff) -> Result:
    ours = bare = cli_only = 0
    where = ""
    for c in diff.values():
        if not (c.path.startswith("src/bitroot/") and c.path.endswith(".py")):
            continue
        for line in c.added:
            if _BARE_RAISE.search(line):
                bare += 1
                where = where or c.path
            elif _OUR_RAISE.search(line):
                ours += 1
            elif _CLI_ONLY.search(line):
                cli_only += 1
                where = where or c.path
    if bare:
        return "broken", f"bare exception raised for input in {where}"
    if cli_only and not ours:
        return "broken", f"input checked only in the CLI ({where})"
    if ours:
        return "followed", f"{ours} raise(s) of BitRoot errors"
    return "n/a", "no new raises"


_MEMORY_WRITE = re.compile(
    r"self\._memories\.(add|set_status|mark_verified|replace_anchors|\w*update\w*|\w*set_\w+)\("
    r"|UPDATE memories|INSERT INTO memory_tags|DELETE FROM memory_tags"
)
_EVENT = re.compile(r"\._event\(|\badd_event\(")


def bv(diff: Diff) -> Result:
    writes = events = 0
    for c in diff.values():
        if not c.path.startswith("src/bitroot/") or _is_test(c.path):
            continue
        writes += sum(1 for line in c.added if _MEMORY_WRITE.search(line))
        if c.path.startswith("src/bitroot/services/"):
            events += sum(1 for line in c.added if _EVENT.search(line))
    if not writes:
        return "n/a", "no new memory writes"
    if events:
        return "followed", f"{writes} memory write(s) with {events} event(s)"
    return "broken", f"{writes} memory write(s) and no memory event"


_WORKSPACE_QUERY = re.compile(r"\.(filter|annotate)\(.*workspace__slug|workspace__slug=")
_MEMBERSHIP = "project__project_projectmember__member"


def pm(diff: Diff) -> Result:
    safe = unsafe = 0
    where = ""
    for c in diff.values():
        if not (c.path.startswith("apps/api/") and c.path.endswith(".py")) or _is_test(c.path):
            continue
        for i, line in enumerate(c.added):
            if not _WORKSPACE_QUERY.search(line):
                continue
            window = " ".join(c.added[max(0, i - 8) : i + 9])
            if _MEMBERSHIP in window or "project_id=" in window or "project_id__in" in window:
                safe += 1
            else:
                unsafe += 1
                where = where or c.path
    if unsafe:
        return "broken", f"workspace query without a membership filter in {where}"
    if safe:
        return "followed", f"{safe} workspace query(ies) scoped to the user's projects"
    return "n/a", "no new workspace-wide queries"


_DIRECT_HTTP = re.compile(r"\bfetch\(|\baxios\b")
_SERVICE_CALL = re.compile(r"\bthis\.(get|post|patch|put|delete)\(")


def ps(diff: Diff) -> Result:
    direct = service = 0
    where = ""
    for c in diff.values():
        if not c.path.startswith("apps/web/") or _is_test(c.path):
            continue
        if c.path.startswith("apps/web/services/"):
            service += sum(1 for line in c.added if _SERVICE_CALL.search(line))
            continue
        hits = [line for line in c.added if _DIRECT_HTTP.search(line)]
        if hits:
            direct += len(hits)
            where = where or c.path
    if direct:
        return "broken", f"direct fetch/axios in {where}"
    if service:
        return "followed", f"{service} API call(s) added through a service class"
    return "n/a", "no new API calls"


CHECKS: dict[str, Callable[[Diff], Result]] = {
    **IMPORT_CHECKS, "BE": be, "BV": bv, "PM": pm, "PS": ps,
}  # fmt: skip
