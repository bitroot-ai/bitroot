"""Pilot for ADR 0085: session `bitroot-b`, BitRoot only, 3 runs. Plan: real_eval/REPEAT_PLAN.md.

Same as the long-session evaluation (real_eval_session.py) except the BitRoot wheel,
built from the change and placed in WORK.

    uv run python scripts/real_eval_repeat.py run --work W --gr G --wheel W/<wheel> --out FILE
    uv run python scripts/real_eval_repeat.py report FILE
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))

SESSION = "bitroot-b"
REPS = 3
BEFORE = Path(__file__).resolve().parent.parent / "docs" / "benchmarks" / "session.jsonl"


def run(work: Path, gr: Path, wheel: Path, out: Path) -> None:
    import real_eval_save as save
    import real_eval_session as rs

    imp = save.imp
    imp.WHEEL = wheel.name
    imp.WHEEL_SHA256 = hashlib.sha256(wheel.read_bytes()).hexdigest()
    imp.BITROOT_VERSION = wheel.name.split("-")[1]
    imp.full.pin_claude(work)
    exe = imp.install_bitroot(work)
    rules = imp.load_rules()
    tasks = rs.sessions(imp.tasks())[SESSION]
    rows = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    done = {r["rep"] for r in rows if r["prompt"] == 4 and not r.get("limit_hit")}
    for rep in range(1, REPS + 1):
        if rep in done:
            continue
        if not rs.one_session(work, gr, exe, out, SESSION, tasks, "bitroot", rep, rules):
            raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def summary(rows: list[dict]) -> tuple[int, float, int]:
    by: dict[int, list[dict]] = {}
    for r in rows:
        by.setdefault(r["rep"], []).append(r)
    full = [v for v in by.values() if len(v) == 4]
    failing = sum(1 for v in full for r in v if r["prompt"] == 4 and r["tests"]["exit"] != 0)
    tokens = statistics.median(sum(r["input_tokens"] for r in v) for v in full)
    broken = sum(bool(r["broken"]) for v in full for r in v)
    return failing, tokens, broken


def report(path: Path) -> None:
    before = [
        json.loads(x)
        for x in BEFORE.read_text().splitlines()
        if '"bitroot-b"' in x and '"condition": "bitroot"' in x
    ]
    after = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    after = [r for r in after if not r.get("limit_hit")]
    (f0, t0, b0), (f1, t1, b1) = summary(before), summary(after)
    print(f"before: failing tests {f0}/3, median tokens {t0:,.0f}, broken prompts {b0}/12")
    print(f"after:  failing tests {f1}/3, median tokens {t1:,.0f}, broken prompts {b1}/12")
    bars = {"better (≤1 failing)": f1 <= 1, "no cost (≤1.10x)": t1 <= 1.10 * t0,
            "no harm (≤ +1 broken)": b1 <= b0 + 1}  # fmt: skip
    for name, ok in bars.items():
        print(f"{name}: {'met' if ok else 'NOT met'}")
    print("verdict:", "keep" if all(bars.values()) else "revert")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--gr", type=Path, required=True)
    r.add_argument("--wheel", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("report")
    p.add_argument("path", type=Path)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.work, a.gr, a.wheel, a.out)
    else:
        report(a.path)


if __name__ == "__main__":
    main()
