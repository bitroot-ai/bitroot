"""High-severity recall for a recorded run of the sixth held-out set.

A rule is high severity when rules.json tags it `severity:high`. For each task, the
applicable high-severity rules are those in its `expected` and `also` lists. This
prints, per task and in total, how many the briefing showed. Rules shown that do not
apply, high severity or not, are counted as false positives by `recall_eval.py`.

    uv run python scripts/recall_holdout6/high_recall.py \\
        docs/benchmarks/recall-holdout6-scale.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def high_ids() -> set[str]:
    rules = json.loads((HERE / "rules.json").read_text())
    return {r["id"] for r in rules if "severity:high" in r.get("tags", [])}


def high_recall(rows: list[dict], tasks: list[dict], high: set[str]) -> dict:
    by_id = {t["id"]: t for t in tasks}
    shown_total = applicable_total = 0
    per_task = {}
    for row in rows:
        if row.get("summary") or "task" not in row:
            continue
        task = by_id[row["task"]]
        applicable = [i for i in task["expected"] + task["also"] if i in high]
        shown = [i for i in applicable if i in row["shown_ids"]]
        per_task[row["task"]] = (len(shown), len(applicable))
        shown_total += len(shown)
        applicable_total += len(applicable)
    return {"per_task": per_task, "shown": shown_total, "applicable": applicable_total}


def main() -> None:
    rows = [json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines() if x.strip()]
    tasks = json.loads((HERE / "tasks.json").read_text())
    result = high_recall(rows, tasks, high_ids())
    for task, (shown, applicable) in result["per_task"].items():
        print(f"  {task:18} high-severity rules shown {shown}/{applicable}")
    print(f"high-severity recall {result['shown']}/{result['applicable']}")


if __name__ == "__main__":
    main()
