"""Do a repository's own written rules (AGENTS.md, CLAUDE.md, ADRs) reach the briefing?

Imports polar's, excalidraw's and halo's instruction files and ADRs into a copy of
each index (``homes/<name>-import``) with ``bitroot memory import``, then sends the
prompt hook a task that one rule clearly governs and checks that rule's title is in
the briefing. Tasks were written from the rule text; they are not held out.

    python scripts/realworld/imported_rules.py → docs/benchmarks/realworld-imported-rules.json
"""

from __future__ import annotations

import json
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, RW_ROOT, home, repo_path, run

CASES = {
    "polar": [
        ("Add an endpoint error for when a product is missing, returning 404", "ADR-0002"),
        ("Write a migration that adds and backfills a column on the order table", "ADR-0006"),
        (
            "Filter subscriptions where cancel_at_period_end is true in a SQLAlchemy query",
            "ADR-0009",
        ),
        ("Send the customer's email address to the telemetry span when checkout fails", "ADR-0013"),
        ("Add a new scope for reading disputes and require it on the endpoint", "ADR-0015"),
        ("Call the LLM API with the full customer record to summarise a support case", "ADR-0012"),
    ],
    "excalidraw": [
        ("Add a new React component for the toolbar", "React Guidelines"),
        ("Rename some TypeScript helper functions", "Naming Conventions"),
        ("Add a new translation string for the export dialog", "Crowdin"),
    ],
    "halo": [
        (
            "Add a REST endpoint in the application module that depends on a class from api",
            "Cross-Module Rules",
        ),
        ("Build and run the tests for the project", "Quick Commands"),
    ],
}


def ihome(name: str) -> Path:
    return RW_ROOT / "homes" / f"{name}-import"


def main() -> None:
    out = {}
    for name, cases in CASES.items():
        shutil.rmtree(ihome(name), ignore_errors=True)
        shutil.copytree(home(name), ihome(name))
        imp = json.loads(
            run(
                ["memory", "import", "-p", str(repo_path(name)), "--json"],
                name,
                home_dir=ihome(name),
            )["stdout"]
        )
        rows = []
        for prompt, want in cases:
            event = {
                "hook_event_name": "UserPromptSubmit",
                "session_id": uuid.uuid4().hex,
                "cwd": str(repo_path(name)),
                "prompt": prompt,
            }
            o = run(["hook", "run"], name, home_dir=ihome(name), stdin=json.dumps(event))
            text = (
                json.loads(o["stdout"])["hookSpecificOutput"]["additionalContext"]
                if o["stdout"].strip()
                else ""
            )
            rules = [
                ln
                for ln in text.splitlines()
                if ln.startswith("- ") and ":" in ln and "/" not in ln.split(":")[0]
            ]
            rows.append(
                {
                    "prompt": prompt,
                    "wanted": want,
                    "in_briefing": want in text,
                    "rules_shown": [r[:110] for r in rules][:8],
                    "latency_s": o["wall_s"],
                }
            )
            print(name, want, want in text)
        out[name] = {
            "imported_files": imp["files"],
            "imported": len(imp["added"]),
            "titles": imp["added"],
            "cases": rows,
            "found": f"{sum(r['in_briefing'] for r in rows)}/{len(rows)}",
        }
    (BENCH / "realworld-imported-rules.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
