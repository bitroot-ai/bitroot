"""Supplementary, descriptive analysis of the full real-repository evaluation.

The pre-registered analysis is `real_eval_full.py report` (FULL_PLAN.md, "Analysis");
this script does not replace or re-decide it. It adds what that report does not print:
completeness against the 240 planned runs, output and total tokens, a Wilson interval
per cell, every broken check with its likely cause, results per rule, high-severity
rules Bitroot's briefing missed, and the discordant cases worth reading by hand.

It reuses the frozen runner's scoring (`scored`, `stopped_by_limit`, `broken_rate`) and
never writes to the results file. Plan: docs/benchmarks/ANALYSIS_PLAN.md.

    uv run python scripts/real_eval_supplement.py docs/benchmarks/real-full.jsonl
    uv run python scripts/real_eval_supplement.py FILE --interim   # before all 240 are in
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Iterable
from math import sqrt
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_eval_full as full

Row = dict[str, Any]
Key = tuple[str, str, str, str, int]  # task, agent, arm, condition, rep


def load(path: Path, logs: Path | None = None) -> tuple[list[Row], list[Row]]:
    """Every recorded attempt and the scored runs, scored exactly as the frozen report does."""
    every = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    logs = logs or path.parent / path.stem
    for r in every:
        r["limit_hit"] = full.stopped_by_limit(r, logs)
    return every, full.scored(every)


def key(r: Row) -> Key:
    return (r["task"], r["agent"], r["arm"], r["condition"], r["rep"])


def planned(tasks: Iterable[str], agent: str = "claude", reps: int = full.REPS) -> set[Key]:
    return {(t, agent, arm, cond, rep) for t in tasks for arm, cond in full.CELLS
            for rep in range(1, reps + 1)}  # fmt: skip


def completeness(every: list[Row], rows: list[Row], plan: set[Key]) -> dict[str, Any]:
    have = {key(r) for r in rows}
    return {
        "planned": len(plan),
        "scored": len(have & plan),
        "missing": sorted(plan - have),
        "unplanned": sorted(have - plan),
        "attempts": len(every),
        "limit_stopped": sum(bool(r["limit_hit"]) for r in every),
        "nonzero_exit": sorted(key(r) for r in rows if r.get("exit")),
        "labels": sorted({str(r.get("label")) for r in every}),
        "versions": sorted({(str(r.get("model_id")), str(r.get("agent_version"))) for r in rows}),
    }


def wilson(broken: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion; (nan, nan) when n is 0."""
    if n == 0:
        return float("nan"), float("nan")
    p = broken / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else float("nan")


def cells(rows: list[Row]) -> list[dict[str, Any]]:
    out = []
    for agent in full.AGENTS:
        for arm, cond in full.CELLS:
            sel = [r for r in rows if (r["agent"], r["arm"], r["condition"]) == (agent, arm, cond)]
            if not sel:
                continue
            broken, n = full.broken_rate(sel)
            known_out = [r["output_tokens"] for r in sel if r.get("output_tokens") is not None]
            out.append({
                "agent": agent, "arm": arm, "condition": cond, "runs": len(sel),
                "broken": broken, "applicable": n, "ci": wilson(broken, n),
                "input_median": _median([r.get("input_tokens") or 0 for r in sel]),
                "input_total": sum(r.get("input_tokens") or 0 for r in sel),
                "output_median": _median(known_out),
                "output_total": sum(known_out),
                "output_recorded": len(known_out),
                "cost_total": sum(r.get("cost_usd") or 0 for r in sel),
                "turns_median": _median([r.get("turns") or 0 for r in sel]),
            })  # fmt: skip
    return out


def cause(r: Row, rule: str) -> str:
    """Why the agent may not have known the rule. A hypothesis per condition, not a finding."""
    if r["condition"] == "none":
        return "no rules given"
    if r["condition"] == "rulesfile":
        return "rule was in the rules file"
    stage = (r.get("retrieval") or {}).get(rule, {}).get("stage")
    if rule in (r.get("received") or []):
        return "rule was in the briefing"
    return f"not in the briefing ({stage})" if stage else "not in the briefing (stage unknown)"


def violations(rows: list[Row], severity: dict[str, str]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        for rule, (verdict, reason) in r["rules"].items():
            if verdict == "broken":
                out.append({"task": r["task"], "arm": r["arm"], "condition": r["condition"],
                            "rep": r["rep"], "rule": rule, "severity": severity.get(rule, "?"),
                            "reason": reason, "cause": cause(r, rule)})  # fmt: skip
    return sorted(out, key=lambda v: (v["rule"], v["task"], v["arm"], v["condition"], v["rep"]))


def per_rule(rows: list[Row]) -> dict[str, dict[tuple[str, str], list[int]]]:
    table: dict[str, dict[tuple[str, str], list[int]]] = {}
    for r in rows:
        for rule, (verdict, _) in r["rules"].items():
            if verdict == "n/a":
                continue
            cell = table.setdefault(rule, {}).setdefault((r["arm"], r["condition"]), [0, 0])
            cell[0] += verdict == "broken"
            cell[1] += 1
    return table


def missed_high(rows: list[Row], severity: dict[str, str]) -> list[dict[str, Any]]:
    """High-severity checked rules missing from a Bitroot run's briefing, and their verdict."""
    out = []
    for r in rows:
        if r["condition"] != "bitroot":
            continue
        for rule, (verdict, _) in r["rules"].items():
            if severity.get(rule) == "high" and rule not in (r.get("received") or []):
                out.append({"task": r["task"], "arm": r["arm"], "rep": r["rep"], "rule": rule,
                            "verdict": verdict, "cause": cause(r, rule)})  # fmt: skip
    return out


def run_name(r: Row) -> str:
    name = f"{r['task']}-{r['agent']}-{r['arm']}-{r['condition']}-r{r['rep']}"
    return name + (f"-a{r['attempt']}" if (r.get("attempt") or 1) > 1 else "")


def discordant(rows: list[Row], a: str = "bitroot", b: str = "rulesfile") -> list[dict[str, Any]]:
    """Checks one condition broke and the other followed, same task, arm, rep and rule:
    the cases to read by hand (diffs are in the work directory's logs/)."""
    by: dict[tuple[str, str, int, str], Row] = {}
    for r in rows:
        by[(r["task"], r["arm"], r["rep"], r["condition"])] = r
    out = []
    for (task, arm, rep, cond), ra in sorted(by.items()):
        rb = by.get((task, arm, rep, b))
        if cond != a or rb is None:
            continue
        for rule, (va, reason_a) in ra["rules"].items():
            vb, reason_b = rb["rules"].get(rule, ("n/a", ""))
            if {va, vb} == {"broken", "followed"}:
                out.append({"task": task, "arm": arm, "rep": rep, "rule": rule,
                            "broken_by": a if va == "broken" else b,
                            "reason": reason_a if va == "broken" else reason_b,
                            "diffs": [f"{run_name(ra)}.diff", f"{run_name(rb)}.diff"]})  # fmt: skip
    return out


def severities() -> dict[str, str]:
    rules = json.loads((full.SUITE / "rules_full.json").read_text())
    return {r["id"]: r.get("severity", "?") for repo in ("plane", "bitroot") for r in rules[repo]}


def task_ids() -> list[str]:
    return [t["id"] for t in json.loads((full.SUITE / "tasks_full.json").read_text())]


def _pct(x: float) -> str:
    return "  n/a" if x != x else f"{100 * x:5.1f}"


def report(path: Path, logs: Path | None, interim: bool) -> int:
    every, rows = load(path, logs)
    c = completeness(every, rows, planned(task_ids()))
    print(f"{path}: {c['attempts']} attempts, {c['limit_stopped']} stopped by the usage limit, "
          f"{c['scored']}/{c['planned']} planned runs scored; labels {c['labels']}")  # fmt: skip
    print(f"model / agent versions: {c['versions']}")
    if c["unplanned"]:
        print(f"scored runs outside the plan: {c['unplanned']}")
    if c["nonzero_exit"]:
        print(f"scored runs with a non-zero exit (kept, as the plan says): {c['nonzero_exit']}")
    if c["missing"]:
        print(f"missing runs ({len(c['missing'])}):")
        for k in c["missing"]:
            print(f"  {k[0]} {k[2]}/{k[3]} r{k[4]}")
        if "confirmatory" in c["labels"] and not interim:
            print("\nThe confirmatory run is incomplete: no results printed. "
                  "Pass --interim to see them anyway (not for any claim).")  # fmt: skip
            return 2
        print("\nINTERIM: incomplete data, not for any claim.")
    sev = severities()

    print("\ncell              runs  broken/applic.  rate%  95% CI (Wilson)   "
          "input med / total     output med / total   cost   turns")  # fmt: skip
    for x in cells(rows):
        lo, hi = x["ci"]
        rate = x["broken"] / x["applicable"] if x["applicable"] else float("nan")
        out_note = (
            "" if x["output_recorded"] == x["runs"] else f" ({x['output_recorded']} recorded)"
        )
        b, n = x["broken"], x["applicable"]
        print(f"{x['arm']:5} {x['condition']:9} {x['runs']:>5}  {b:>5}/{n:<6}"
              f"  {_pct(rate)}  [{_pct(lo)}, {_pct(hi)}]  "
              f"{x['input_median']:>9,.0f} / {x['input_total']:>11,}  "
              f"{x['output_median']:>7,.0f} / {x['output_total']:>9,}{out_note}  "
              f"${x['cost_total']:6.2f}  {x['turns_median']:>4.0f}")  # fmt: skip

    print("\nbroken / applicable per rule (arm/condition):")
    table = per_rule(rows)
    for rule in sorted(table):
        parts = [f"{arm}/{cond} {b}/{n}" for (arm, cond), (b, n) in sorted(table[rule].items())]
        print(f"  {rule:4} {sev.get(rule, '?'):6}  " + "; ".join(parts))

    vs = violations(rows, sev)
    print(f"\nevery broken check ({len(vs)}); cause = what the agent was given, a hypothesis:")
    for v in vs:
        print(f"  {v['rule']:4} {v['severity']:6} {v['task']:30} {v['arm']}/{v['condition']} "
              f"r{v['rep']}  {v['cause']}; {v['reason']}")  # fmt: skip

    mh = missed_high(rows, sev)
    print(f"\nhigh-severity rules missing from Bitroot's briefing ({len(mh)}):")
    for m in mh:
        print(
            f"  {m['rule']:4} {m['task']:30} {m['arm']} r{m['rep']}  {m['verdict']:8} {m['cause']}"
        )

    dc = discordant(rows)
    print(f"\ndiscordant checks, bitroot vs rulesfile ({len(dc)}); read these diffs by hand:")
    for d in dc:
        print(f"  {d['rule']:4} {d['task']:30} {d['arm']} r{d['rep']}  broken by {d['broken_by']}: "
              f"{d['reason']}  [{', '.join(d['diffs'])}]")  # fmt: skip
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--logs", type=Path, help="the run's transcripts (default: next to FILE)")
    parser.add_argument("--interim", action="store_true",
                        help="print results although planned runs are missing")  # fmt: skip
    args = parser.parse_args()
    raise SystemExit(report(args.file, args.logs, args.interim))


if __name__ == "__main__":
    main()
