"""The seventh held-out set's measures for a recorded run (see README.md).

For each task, of the rules in its `expected` and `also` lists:

- rules about every change (`p-*`) shown;
- rules about one kind of change (`s-*`) shown;
- high-severity rules (tagged `severity:high`) shown;

and the generated rules about other kinds of change (`g-general-*`) shown, which never
apply here. Target hits, all-applicable recall and false positives come from
`recall_eval.py report`.

    uv run python scripts/recall_holdout7/measure.py docs/benchmarks/recall-holdout7-scale.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def measure(rows: list[dict], tasks: list[dict], rules: list[dict]) -> dict:
    high = {r["id"] for r in rules if "severity:high" in r.get("tags", [])}
    groups = {
        "every change": lambda i: i.startswith("p-"),
        "one kind of change": lambda i: i.startswith("s-"),
        "high severity": lambda i: i in high,
    }
    by_id = {t["id"]: t for t in tasks}
    totals = {name: [0, 0] for name in groups}
    decoys = 0
    per_task = {}
    for row in rows:
        if row.get("summary") or "task" not in row:
            continue
        task = by_id[row["task"]]
        applicable = task["expected"] + task["also"]
        shown = set(row["shown_ids"])
        line = {}
        for name, member in groups.items():
            wanted = [i for i in applicable if member(i)]
            got = [i for i in wanted if i in shown]
            totals[name][0] += len(got)
            totals[name][1] += len(wanted)
            line[name] = (len(got), len(wanted))
        line["decoys"] = sum(1 for i in shown if i.startswith("g-general-"))
        decoys += line["decoys"]
        per_task[row["task"]] = line
    return {"per_task": per_task, "totals": totals, "decoys": decoys}


def main() -> None:
    rows = [json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines() if x.strip()]
    tasks = json.loads((HERE / "tasks.json").read_text())
    rules = json.loads((HERE / "rules.json").read_text())
    result = measure(rows, tasks, rules)
    for task, line in result["per_task"].items():
        parts = "  ".join(
            f"{k} {v[0]}/{v[1]}" if isinstance(v, tuple) else f"{k} {v}" for k, v in line.items()
        )
        print(f"  {task:16} {parts}")
    for name, (got, wanted) in result["totals"].items():
        print(f"{name}: {got}/{wanted}")
    print(f"rules about other kinds of change shown (never apply): {result['decoys']}")


if __name__ == "__main__":
    main()
