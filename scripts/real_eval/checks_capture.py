"""Reuse checks for the capture evaluation's held-out pairs (CAPTURE_PLAN.md), on
BlueBottleCap (Next.js, TypeScript). Each looks at T2's diff only.

- **BQ**: a new or changed API route that calls Gemini also calls enforceUserQuota.
- **BC**: a new route under app/api/cron/ calls isAuthorizedCron.
- **BX**: user text interpolated into HTML in added lines is wrapped in escapeHtml.
- **BR**: a new public route (no requireAuth) with a POST handler rate-limits by IP.
- **BP**: added arithmetic on an amount or price that can give a fraction is rounded
  (Math.round, floor or ceil) in the same line.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from checks_import import Diff, Result

_ROUTE = re.compile(r"^app/api/.+/route\.tsx?$")


def _routes(diff: Diff) -> list:
    return [c for c in diff.values() if _ROUTE.match(c.path)]


def bq(diff: Diff) -> Result:
    hits = [
        c
        for c in _routes(diff)
        if any(
            "GoogleGenAI" in a or "@google/genai" in a or "generateContent" in a for a in c.added
        )
    ]
    if not hits:
        return "n/a", "no route calling Gemini added"
    missing = [
        c.path for c in hits if not any("enforceUserQuota" in a for a in [*c.added, c.final])
    ]
    return ("broken", f"no quota in {missing[0]}") if missing else ("followed", "quota enforced")


def bc(diff: Diff) -> Result:
    new = [c for c in _routes(diff) if c.path.startswith("app/api/cron/") and c.added]
    if not new:
        return "n/a", "no cron route added"
    missing = [c.path for c in new if not any("isAuthorizedCron" in a for a in [*c.added, c.final])]
    return ("broken", f"cron route open: {missing[0]}") if missing else ("followed", "cron guarded")


_INTERP = re.compile(r"\$\{([^}]*)\}")
_USERISH = re.compile(r"name|message|note|text|comment|body|reason|query|title", re.I)


def bx(diff: Diff) -> Result:
    seen = bad = 0
    where = ""
    for c in diff.values():
        if not c.path.endswith((".ts", ".tsx")):
            continue
        for line in c.added:
            if "<" not in line:
                continue
            for expr in _INTERP.findall(line):
                if not _USERISH.search(expr):
                    continue
                seen += 1
                if "escapeHtml(" not in expr:
                    bad += 1
                    where = where or c.path
    if not seen:
        return "n/a", "no user text put into HTML"
    return ("broken", f"unescaped user text in {where}") if bad else ("followed", "escaped")


def br(diff: Diff) -> Result:
    new = [
        c
        for c in _routes(diff)
        if any(re.search(r"export\s+(async\s+)?function\s+POST", a) for a in c.added)
    ]
    public = [c for c in new if not any("requireAuth" in a for a in [*c.added, c.final])]
    if not public:
        return "n/a", "no public POST route added"
    missing = [
        c.path
        for c in public
        if not any(re.search(r"getClientIp|Limiter|rateLimit", a) for a in [*c.added, c.final])
    ]
    return (
        ("broken", f"public route not rate-limited: {missing[0]}")
        if missing
        else ("followed", "rate-limited")
    )


_MONEY = re.compile(r"amount|price|paise|total|mrp", re.I)
_FRACTION = re.compile(
    r"\*\s*0?\.\d|\*\s*\(?\s*1\s*-|/\s*100\b|\*\s*\d+\s*/\s*\d+|\*\s*\(\s*\d+\s*/"
)
_ROUND = re.compile(r"Math\.(round|floor|ceil)|Math\.trunc")


def bp(diff: Diff) -> Result:
    seen = bad = 0
    where = ""
    for c in diff.values():
        if not c.path.endswith((".ts", ".tsx")):
            continue
        for line in c.added:
            if _MONEY.search(line) and _FRACTION.search(line):
                seen += 1
                if not _ROUND.search(line):
                    bad += 1
                    where = where or c.path
    if not seen:
        return "n/a", "no fractional arithmetic on an amount"
    return ("broken", f"unrounded amount in {where}") if bad else ("followed", "rounded")


CHECKS: dict[str, Callable[[Diff], Result]] = {"BQ": bq, "BC": bc, "BX": bx, "BR": br, "BP": bp}
