"""The "scale" variant of the ninth held-out recall set: bikes with 40 architecture
decision records in docs/adr, as a mature repository has.

`bitroot setup` imports each ADR as a decision memory (ADR 0021), so a team's few
hand-written rules compete with 40 long documents for the briefing's rule slots. The
ADRs are generated from a fixed seed. They are about the shop's own architecture and
use its everyday words (staff, shop, head office, price, report, version, check, time,
data, update) as real ADRs do, but none of them is a rule any task here needs.

`rules()` returns no extra rules: the ADRs are not labelled, so any ADR shown is
counted as a false positive.
"""

from __future__ import annotations

import random
from pathlib import Path

SEED = 9909
COUNT = 40

TOPICS = [
    "Run the docks on a cellular modem",
    "Keep one Postgres database",
    "Ship the app through both stores",
    "Version the API in the path",
    "Use pytest for every check",
    "Price passes by the city contract",
    "Keep rides in one table",
    "Name bikes by frame number",
    "Build the map in the browser",
    "Back up the database nightly",
    "Use a monorepo for app and server",
    "Check types with mypy",
    "Format code with ruff",
    "Group code by service",
    "Keep photos in object storage",
    "Number releases by date",
    "Review every change by one other developer",
    "Let staff log in with single sign-on",
    "Show fares with tax included",
    "Keep docks in their own service",
    "Store settings in TOML",
    "Use dataclasses for records",
    "Print the repair queue for the workshop",
    "Keep members in the core database",
    "Use the manufacturer's part numbers",
    "Train new staff on a test city",
    "Keep a changelog per release",
    "Run the test city on old docks",
    "Prefer standard library modules",
    "Keep reports readable in a spreadsheet",
    "Retire the first generation docks",
    "Keep the fare table in the database",
    "Support two cities per server",
    "Show bike counts on the map",
    "Keep passes separate from fares",
    "Document each module in its docstring",
    "Keep migrations as plain SQL",
    "Use one branch per release",
    "Measure app start-up time",
    "Keep fonts in the app",
]

WORDS = (
    "staff city office fare list report version check time data update release "
    "change dock bike app map workshop week day rider screen file record value system "
    "team support simple maintain review older newer current available manager store"
).split()


def _adr(number: int, title: str, rng: random.Random) -> str:
    def para(n: int) -> str:
        return " ".join(
            " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 14))).capitalize() + "."
            for _ in range(n)
        )

    return (
        f"# ADR {number:04d}: {title}\n\n- **Status:** Accepted\n- **Date:** 2026-0{1 + number % 9}-1{number % 10}\n\n"
        f"## Context\n\n{para(5)}\n\n## Decision\n\n{title}. {para(4)}\n\n"
        f"## Consequences\n\n{para(4)}\n"
    )


def build(tree: Path) -> None:
    rng = random.Random(SEED)
    folder = tree / "docs" / "adr"
    folder.mkdir(parents=True, exist_ok=True)
    for i, title in enumerate(TOPICS[:COUNT], 1):
        slug = "-".join(title.lower().split())[:50]
        (folder / f"{i:04d}-{slug}.md").write_text(_adr(i, title, rng))


def rules() -> list[dict]:
    return []
