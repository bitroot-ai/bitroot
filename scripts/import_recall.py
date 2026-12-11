"""Recall with rules that arrive through `bitroot memory import` (ADR 0048).

Combines per-set runs of `recall_eval.py run --import named|bare` into one file, and
summarises one: target hits, applicable rules shown, false positives, rules about every
change (`p-*`) and high-severity rules, over all seven recall sets.

    for n in "" 2 3 4 5 6 7; do
      uv run python scripts/recall_eval.py run --suite scripts/recall_holdout$n \\
          --variant scale --import named --out DIR/h$n.jsonl
    done
    uv run python scripts/import_recall.py combine DIR OUT.jsonl
    uv run python scripts/import_recall.py report OUT.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPTS = Path(__file__).parent


def combine(folder: Path, out: Path) -> None:
    if out.exists():
        sys.exit(f"{out} exists; write to a new file.")
    rows = []
    for path in sorted(folder.glob("*.jsonl")):
        lines = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
        suite = lines[-1]["suite"]
        rows += [{"suite": suite, **r} for r in lines]
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def report(path: Path) -> dict[str, Any]:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    total = dict.fromkeys(
        ("tasks", "hits", "applicable_shown", "applicable", "false_positives", "rules_shown",
         "every_shown", "every", "high_shown", "high"),
        0,
    )  # fmt: skip
    for row in rows:
        if row.get("summary"):
            continue
        suite = SCRIPTS / row["suite"]
        task = next(t for t in json.loads((suite / "tasks.json").read_text())
                    if t["id"] == row["task"])  # fmt: skip
        high = {r["id"] for r in json.loads((suite / "rules.json").read_text())
                if "severity:high" in r.get("tags", [])}  # fmt: skip
        applicable = task["expected"] + task.get("also", [])
        shown = set(row["shown_ids"])
        total["tasks"] += 1
        total["hits"] += row["hit"]
        total["applicable_shown"] += row["applicable_shown"]
        total["applicable"] += row["applicable"]
        total["false_positives"] += len(row["false_positives"])
        total["rules_shown"] += row["shown"]
        for key, member in (("every", lambda i: i.startswith("p-")), ("high", high.__contains__)):
            wanted = [i for i in applicable if member(i)]
            total[key] += len(wanted)
            total[f"{key}_shown"] += sum(i in shown for i in wanted)
    t = total
    print(
        f"target {t['hits']}/{t['tasks']}; applicable {t['applicable_shown']}/{t['applicable']}; "
        f"false positives {t['false_positives']} of {t['rules_shown']}; rules about every "
        f"change {t['every_shown']}/{t['every']}; high severity {t['high_shown']}/{t['high']}"
    )
    return total


if __name__ == "__main__":
    if sys.argv[1] == "combine":
        combine(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        report(Path(sys.argv[2]))
