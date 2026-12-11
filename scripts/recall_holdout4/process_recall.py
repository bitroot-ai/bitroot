"""Process-rule recall for a recorded run of the fourth held-out set.

A process rule (id starting "p-") is about changes in general: tests, the changelog,
migrations, make check, docstrings. For each task, the applicable process rules are
those in its `expected` and `also` lists. This prints, per task and in total, how many
of them the briefing showed, and how often `p-tests` was shown.

    uv run python scripts/recall_holdout4/process_recall.py \\
        docs/benchmarks/recall-holdout4-scale.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TASKS = Path(__file__).parent / "tasks.json"


def process_recall(rows: list[dict], tasks: list[dict]) -> dict:
    by_id = {t["id"]: t for t in tasks}
    shown_total = applicable_total = tests_shown = 0
    per_task = {}
    for row in rows:
        if row.get("summary") or "task" not in row:
            continue
        task = by_id[row["task"]]
        applicable = [i for i in task["expected"] + task["also"] if i.startswith("p-")]
        shown = [i for i in applicable if i in row["shown_ids"]]
        per_task[row["task"]] = (len(shown), len(applicable))
        shown_total += len(shown)
        applicable_total += len(applicable)
        tests_shown += "p-tests" in row["shown_ids"]
    return {
        "per_task": per_task,
        "shown": shown_total,
        "applicable": applicable_total,
        "tests_shown": tests_shown,
        "tasks": len(per_task),
    }


def main() -> None:
    rows = [json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines() if x.strip()]
    result = process_recall(rows, json.loads(TASKS.read_text()))
    for task, (shown, applicable) in result["per_task"].items():
        print(f"  {task:18} process rules shown {shown}/{applicable}")
    print(
        f"process-rule recall {result['shown']}/{result['applicable']}; "
        f"p-tests shown in {result['tests_shown']}/{result['tasks']} tasks"
    )


if __name__ == "__main__":
    main()
