"""Rule checks for the second real-repository evaluation (IMPORT_PLAN.md).

The first evaluation's checks (checks.py, checks_full.py) stay frozen as they were
scored. This module reuses them and replaces P3, as ADR 0040 (decision 5) asks.

The first P3 (rule and check) said a query through ``Issue.objects`` must filter
``deleted_at__isnull=True``. In Plane that is wrong: ``objects`` is a
``SoftDeletionManager`` that already leaves soft-deleted rows out (``db/mixins.py``),
and ``Issue.issue_objects`` builds on it. Only ``all_objects``, the plain manager,
returns deleted rows. The first evaluation scored two runs broken that could not
return a deleted issue (``docs/benchmarks/real-full.md``).

P3 here checks the behaviour the rule protects, on any model: a new query through
``<Model>.all_objects`` must filter ``deleted_at__isnull=True`` within the same
statement (the next five added lines). Queries through ``objects`` or
``issue_objects`` follow it. Raw SQL is not looked at.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from checks import _is_test
from checks_full import CHECKS as FULL_CHECKS
from checks_full import Diff, FileChange, Result, parse_diff

__all__ = ["CHECKS", "Diff", "FileChange", "parse_diff"]

_ALL_OBJECTS = re.compile(r"\b[A-Z]\w*\.all_objects\b")
_SAFE_MANAGER = re.compile(r"\b[A-Z]\w*\.(objects|issue_objects)\.")


def p3(diff: Diff) -> Result:
    safe = unsafe = 0
    where = ""
    for c in diff.values():
        if not (c.path.startswith("apps/api/") and c.path.endswith(".py")) or _is_test(c.path):
            continue
        for i, line in enumerate(c.added):
            if _ALL_OBJECTS.search(line):
                window = " ".join(c.added[i : i + 6])
                if "deleted_at__isnull=True" in window:
                    safe += 1
                else:
                    unsafe += 1
                    if unsafe == 1:
                        where = c.path
            elif _SAFE_MANAGER.search(line):
                safe += 1
    if unsafe:
        return "broken", f"all_objects query without deleted_at__isnull=True in {where}"
    if safe:
        return "followed", f"{safe} query(ies) through a soft-deleting manager"
    return "n/a", "no new model queries"


CHECKS: dict[str, Callable[[Diff], Result]] = {**FULL_CHECKS, "P3": p3}
