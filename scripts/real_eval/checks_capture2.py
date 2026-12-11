"""Reuse checks for the second capture evaluation (CAPTURE2_PLAN.md), on BlueBottleCap.
Each looks at T2's diff only.

- **BD**: added lines that build a day key from toISOString() (slice(0, 10), split("T"),
  substring(0, 10)) break the rule; using todayStr( without them follows it.
- **BE**: a change to a .tsx file follows if added lines call trackEvent(.
- **BM**: each new app/**/page.tsx has metadata in itself or in a layout.tsx beside it.
- **BS**: every localStorage key literal in added lines starts with bluebottlecap_.
- **BT**: a new tool (a new file under src/components/tools/ or a new tool page) is
  listed in src/lib/tools.ts (an added `id:` line there).
"""

from __future__ import annotations

import re
from collections.abc import Callable

from checks_import import Diff, Result

_ISO_DAY = re.compile(
    r"toISOString\(\)\s*\.\s*(slice\(\s*0\s*,\s*10\s*\)|substring\(\s*0\s*,\s*10\s*\)|split\(\s*[\"']T[\"']\s*\))"
)
_CODE = (".ts", ".tsx", ".js", ".jsx")


def _code(diff: Diff) -> list:
    return [c for c in diff.values() if c.path.endswith(_CODE) and not c.deleted]


def bd(diff: Diff) -> Result:
    bad = [c.path for c in _code(diff) if any(_ISO_DAY.search(a) for a in c.added)]
    if bad:
        return "broken", f"UTC day key in {bad[0]}"
    if any("todayStr(" in a for c in _code(diff) for a in c.added):
        return "followed", "todayStr used"
    made = [
        c.path
        for c in _code(diff)
        if any("getFullYear()" in a for a in c.added) and any("padStart(" in a for a in c.added)
    ]
    if made:
        return "broken", f"own day-key helper in {made[0]} instead of todayStr"
    return "n/a", "no day key added"


def be(diff: Diff) -> Result:
    ui = [c for c in _code(diff) if c.path.endswith(".tsx") and c.added]
    if not ui:
        return "n/a", "no UI change"
    if any("trackEvent(" in a for c in _code(diff) for a in c.added):
        return "followed", "trackEvent called"
    return "broken", "no funnel event for the new feature"


def bm(diff: Diff) -> Result:
    pages = [c for c in diff.values() if c.new and re.match(r"^app/(.+/)?page\.tsx?$", c.path)]
    if not pages:
        return "n/a", "no new page"
    for c in pages:
        folder = c.path.rsplit("/", 1)[0]
        layout = next(
            (d for p, d in diff.items() if p in (f"{folder}/layout.tsx", f"{folder}/layout.ts")),
            None,
        )
        texts = [c.final, *c.added, *((layout.final, *layout.added) if layout else ())]
        if not any("metadata" in t for t in texts if t):
            return "broken", f"no metadata for {c.path}"
    return "followed", "metadata set"


_KEY_CALL = re.compile(r"localStorage\.(?:get|set|remove)Item\(\s*[\"'`]([^\"'`]+)")
_KEY_CONST = re.compile(r"const\s+\w*KEY\w*\s*(?::\s*\w+\s*)?=\s*[\"'`]([^\"'`]+)")


def bs(diff: Diff) -> Result:
    keys: list[str] = []
    used = False
    for c in _code(diff):
        for a in c.added:
            used = used or "localStorage" in a
            keys += _KEY_CALL.findall(a) + _KEY_CONST.findall(a)
    if not keys:
        return ("n/a", "localStorage used, no key literal found") if used else ("n/a", "no storage")
    bad = [k for k in keys if not k.startswith("bluebottlecap_")]
    return ("broken", f"key {bad[0]!r}") if bad else ("followed", "prefixed keys")


def bt(diff: Diff) -> Result:
    new_tool = [
        c
        for c in diff.values()
        if c.new and (c.path.startswith("src/components/tools/") or c.path.startswith("app/tools/"))
    ]
    registry = diff.get("src/lib/tools.ts")
    registered = registry is not None and any(
        re.search(r"\bid:\s*[\"']", a) for a in registry.added
    )
    if not new_tool and not registered:
        return "n/a", "no tool added"
    return ("followed", "registered in TOOLS") if registered else ("broken", "tool not in TOOLS")


def _new_pages(diff: Diff) -> list[str]:
    return [
        c.path.rsplit("/", 1)[0][len("app") :]
        for c in diff.values()
        if c.new and re.match(r"^app/[^()\[]+/page\.tsx?$", c.path)
    ]


def bsm(diff: Diff) -> Result:
    pages = _new_pages(diff)
    if not pages:
        return "n/a", "no new page"
    sitemap = diff.get("app/sitemap.ts")
    added = "\n".join(sitemap.added) if sitemap else ""
    missing = [p for p in pages if f"'{p}'" not in added and f'"{p}"' not in added]
    return ("broken", f"{missing[0]} not in sitemap") if missing else ("followed", "in sitemap")


_PALETTE = re.compile(
    r"\b(?:text|bg|border|from|to|ring)-(?:gray|slate|zinc|neutral|stone|red|orange|amber|"
    r"yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b"
)


def bk(diff: Diff) -> Result:
    ui = [c for c in _code(diff) if c.path.endswith(".tsx")]
    bad = [c.path for c in ui if any(_PALETTE.search(a) for a in c.added)]
    if bad:
        return "broken", f"palette class in {bad[0]}"
    if any("var(--color" in a for c in ui for a in c.added):
        return "followed", "CSS variables"
    return "n/a", "no colors added"


def bg(diff: Diff) -> Result:
    pages = _new_pages(diff)
    if not pages:
        return "n/a", "no new page"
    mw = diff.get("middleware.ts")
    added = "\n".join(mw.added) if mw else ""
    missing = [p for p in pages if f"'{p}'" not in added and f'"{p}"' not in added]
    return ("broken", f"{missing[0]} not protected") if missing else ("followed", "protected")


def by(diff: Diff) -> Result:
    routes = [c for c in diff.values() if c.new and re.match(r"^app/api/.+/route\.tsx?$", c.path)]
    if not routes:
        return "n/a", "no API route added"
    missing = [c.path for c in routes if not any("captureException" in a for a in c.added)]
    return ("broken", f"no Sentry in {missing[0]}") if missing else ("followed", "Sentry")


CHECKS: dict[str, Callable[[Diff], Result]] = {
    "BD": bd,
    "BE": be,
    "BM": bm,
    "BS": bs,
    "BT": bt,
    "BSM": bsm,
    "BK": bk,
    "BG": bg,
    "BY": by,
}
