"""The "scale" variant of the eighth held-out recall set: nursery with 40 architecture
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

SEED = 8808
COUNT = 40

TOPICS = [
    "Run the till as a desktop app",
    "Keep one SQLite file per shop",
    "Ship releases as a signed installer",
    "Version the database schema",
    "Use pytest for every check",
    "Print labels through the thermal printer driver",
    "Keep head office reports as CSV",
    "Name SKUs after the supplier",
    "Build the depot screen in the browser",
    "Back up the shop database nightly",
    "Use a monorepo for till and back office",
    "Check types with mypy",
    "Format code with ruff",
    "Group code by shop function",
    "Keep plant photos out of git",
    "Number every release by date",
    "Review every change by one other developer",
    "Let staff log in with a PIN",
    "Show prices with VAT included",
    "Keep the catalogue in one table",
    "Store settings in TOML",
    "Use dataclasses for records",
    "Write the depot schedule to paper",
    "Keep loyalty in the shop database",
    "Use the supplier's delivery notes",
    "Train new staff with a test shop",
    "Keep a changelog per release",
    "Run the test shop on old hardware",
    "Prefer standard library modules",
    "Keep reports readable in a spreadsheet",
    "Retire the old Windows tills",
    "Keep the price list in the database",
    "Support two shops per server",
    "Show stock counts on the till",
    "Keep gift vouchers separate from loyalty",
    "Document each module in its docstring",
    "Keep migrations as plain SQL",
    "Use one branch per release",
    "Measure till start-up time",
    "Keep fonts on the till",
]

WORDS = (
    "staff shop head office price list report version check time data update release "
    "change stock plant till depot van week day customer screen file record value system "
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
