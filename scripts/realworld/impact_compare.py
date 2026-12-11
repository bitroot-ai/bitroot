"""Change impact on the 9 Milestone 2 commits in parsed languages, scored against the
hand review (impact_review.json). Used for ADR 0049: run once before a change to
changes.py and once after, then compare the two files.

    uv run python scripts/realworld/impact_compare.py OUT.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import impact

REVIEW = Path(__file__).resolve().parent / "impact_review.json"


def main() -> None:
    out = Path(sys.argv[1])
    review = json.loads(REVIEW.read_text())["commits"]
    rows = [impact.predict(name, sha) for name in ("polar", "nest", "excalidraw")
            for sha in impact.COMMITS[name]]  # fmt: skip
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    for row in rows:
        entry = next(c for c in review if row["commit"].startswith(c["commit"]))
        real, known = set(entry["real_dependents"]), set(row["known"])
        found = (known | set(row["potential"])) & real
        print(row["repo"], row["commit"][:7], "known", len(known), "real in known",
              len(known & real), "found", f"{len(found)}/{len(real)}", "tests",
              len(row["tests"]))  # fmt: skip


if __name__ == "__main__":
    main()
