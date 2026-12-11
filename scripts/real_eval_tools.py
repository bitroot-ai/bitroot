"""Third real-repository evaluation: the core tool set's token cost (ADR 0057).

Plan and pre-registration: scripts/real_eval/TOOLS_PLAN.md. It reuses the second
evaluation's frozen pieces (real_eval_import.py: tasks, 10-rule set, checks, prompt,
pinned Claude Code 2.1.323) and changes only what the plan changes:

- Bitroot is 0.1.0b9, installed from a wheel pinned by SHA-256, set up on the clone with
  ``bitroot setup --agent claude --yes`` under a per-run HOME, as a user runs it;
- conditions, all on the 10-rule set with CLAUDE.md excluded from the agent's context
  in the Bitroot conditions (as ``bitroot`` in the second evaluation):
  ``none`` (no rules file, no Bitroot), ``full`` (setup's server without
  ``--core-tools``: every read tool, as 0.1.0b8 served them) and ``core`` (setup's
  server as written, ``--core-tools``);
- the briefing hook is the same in ``full`` and ``core``; only the tool set differs.

    uv run python scripts/real_eval_tools.py run --work DIR --out FILE   # installs, stops
    DIR/tool/bitroot/bin/python scripts/real_eval_tools.py run --work DIR --out FILE
    DIR/tool/bitroot/bin/python scripts/real_eval_tools.py report FILE
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval as pilot
import real_eval_full as full
import real_eval_import as imp
from checks_import import parse_diff
from diagnose import received_titles

CONDITIONS = ("none", "full", "core")
BITROOT_CONDITIONS = ("full", "core")
REPS = 3
SEED = 20261209
ARM = "small"  # the 10-rule set
CORE_FLAG = "--core-tools"
WHEEL = "bitroot-0.1.0b9-py3-none-any.whl"
WHEEL_SHA256 = "31f81381e32eaddc5158abab023bb296b598f8078b2ce8ed5a034c940ee661fa"
BITROOT_VERSION = "0.1.0b9"


def install_bitroot(work: Path) -> str:
    """Install the pinned 0.1.0b9 wheel (``work/WHEEL``) into ``work/tool``."""
    wheel = work / WHEEL
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if digest != WHEEL_SHA256:
        raise SystemExit(f"{wheel} has SHA-256 {digest}, not the frozen {WHEEL_SHA256}")
    tool, bin_dir = work / "tool", work / "tool-bin"
    env = os.environ | {"UV_TOOL_DIR": str(tool), "UV_TOOL_BIN_DIR": str(bin_dir)}
    exe = bin_dir / "bitroot"
    if not exe.exists():
        spec = f"bitroot[mcp,api] @ file://{wheel.resolve()}"
        subprocess.run(["uv", "tool", "install", "--force", "--reinstall", "--quiet", spec],
                       env=env, check=True, capture_output=True)  # fmt: skip
    got = subprocess.run([str(exe), "--version"], capture_output=True, text=True).stdout
    if got.strip() != f"bitroot {BITROOT_VERSION}":
        raise SystemExit(f"installed Bitroot reports {got.strip()!r}")
    import bitroot

    where = Path(bitroot.__file__).resolve()
    if bitroot.__version__ != BITROOT_VERSION or tool.resolve() not in where.parents:
        python = tool / "bitroot" / "bin" / "python"
        raise SystemExit(f"Run this script with the installed {BITROOT_VERSION}'s Python:\n"
                         f"  {python} {' '.join(sys.argv)}")  # fmt: skip
    return str(exe)


def server_for(condition: str, link: dict[str, Any]) -> dict[str, Any]:
    """Setup's server; in ``full`` without ``--core-tools``."""
    server = dict(link["server"])
    if CORE_FLAG not in server["args"]:
        raise SystemExit(f"setup's server has no {CORE_FLAG}: {server['args']}")
    if condition == "full":
        server["args"] = [a for a in server["args"] if a != CORE_FLAG]
    return server


def cell_order(task_id: str, rep: int) -> list[str]:
    cells = list(CONDITIONS)
    random.Random(f"{SEED}-{task_id}-{rep}").shuffle(cells)
    return cells


def tool_names(log: Path) -> list[str]:
    """The Bitroot tools the agent was offered (stream-json init event)."""
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            return sorted(t for t in event.get("tools", []) if t.startswith("mcp__bitroot"))
    return []


def run(work: Path, out: Path, reps: int, only: set[str] | None) -> None:
    full.pin_claude(work)
    exe = install_bitroot(work)
    rules = imp.load_rules()[ARM]
    logs = work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    done, attempts = set(), {}
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            key = (row["task"], row["condition"], row["rep"])
            attempts[key] = attempts.get(key, 0) + 1
            if not row.get("limit_hit"):
                done.add(key)
    for rep in range(1, reps + 1):
        for task in imp.tasks():
            if only and task["id"] not in only:
                continue
            for condition in cell_order(task["id"], rep):
                key = (task["id"], condition, rep)
                if key in done:
                    continue
                row = one(work, exe, out, logs, task, condition, rep, rules,
                          attempts.get(key, 0) + 1)  # fmt: skip
                if row["limit_hit"]:
                    raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def one(
    work: Path, exe: str, out: Path, logs: Path, task: dict[str, Any], condition: str,
    rep: int, rules: dict[str, list[dict[str, Any]]], attempt: int,
) -> dict[str, Any]:  # fmt: skip
    name = f"{task['id']}-{condition}-r{rep}" + (f"-a{attempt}" if attempt > 1 else "")
    tree = work / "trees" / name
    pilot.clone(task["repo"], tree)
    repo_rules = rules[task["repo"]]
    rules_bytes = imp.write_rules_file(tree, repo_rules) if condition != "none" else 0
    link = None
    if condition in BITROOT_CONDITIONS:
        link = imp.setup_bitroot(exe, tree, work / "home", work / "fake-home")
        link = {**link, "server": server_for(condition, link)}
    log = logs / f"{name}.jsonl"
    started = time.time()
    # imp.run_claude excludes CLAUDE.md only for the condition named "bitroot".
    result = imp.run_claude(tree, task, "bitroot" if link else condition, link, log)
    wall = round(time.time() - started)
    verdicts, patch = imp.score(task, tree)
    (logs / f"{name}.diff").write_text(patch)
    received, briefing_chars = received_titles(log) if link else ([], 0)
    row = {
        "label": "confirmatory", "attempt": attempt, "limit_hit": full.limit_text(log),
        "task": task["id"], "repo": task["repo"], "agent": "claude", "arm": ARM,
        "condition": condition, "rep": rep, "rules": verdicts, "pinned": full.CLAUDE_VERSION,
        "bitroot": BITROOT_VERSION if link else None,
        "broken": sum(v[0] == "broken" for v in verdicts.values()),
        "followed": sum(v[0] == "followed" for v in verdicts.values()),
        "files_changed": len(parse_diff(patch)), "wall_s": wall, **result,
        "rules_count": len(repo_rules) if condition != "none" else 0,
        "rules_file_bytes": rules_bytes, "bitroot_tools": tool_names(log),
        "briefing_chars": briefing_chars, "received": len(received),
        **full.transcript_facts(log, "claude"),
        "commit": pilot.SOURCES[task["repo"]][1], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }  # fmt: skip
    with out.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
    print(f"{name:44} exit {result['exit']:>3} {wall:>4}s "
          f"in {result.get('input_tokens')}  {marks}", flush=True)  # fmt: skip
    shutil.rmtree(tree, ignore_errors=True)
    return row


# -- report ------------------------------------------------------------------------------


def sign_test(lower: int, higher: int) -> float:
    """Two-sided exact sign test p-value (ties excluded)."""
    from math import comb

    n, k = lower + higher, min(lower, higher)
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("limit_hit")]
    by: dict[str, list[dict[str, Any]]] = {c: [] for c in CONDITIONS}
    for r in rows:
        by[r["condition"]].append(r)
    print(f"{len(rows)} scored runs")
    print("| Condition | Runs | Broken / applicable | Median input | Median first turn "
          "| Median turns | Mean cost |")  # fmt: skip
    print("|---|---|---|---|---|---|---|")
    for c in CONDITIONS:
        rs = by[c]
        if not rs:
            continue
        broken = sum(r["broken"] for r in rs)
        applicable = sum(r["broken"] + r["followed"] for r in rs)

        def med(k: str, rs: list[dict[str, Any]] = rs) -> float:
            return statistics.median(r[k] for r in rs if r.get(k) is not None)

        cost = statistics.mean(r["cost_usd"] or 0 for r in rs)
        print(f"| {c} | {len(rs)} | {broken} / {applicable} ({100 * broken / applicable:.1f}%) "
              f"| {med('input_tokens') / 1000:.0f}k | {med('first_input_tokens') / 1000:.1f}k "
              f"| {med('turns'):g} | ${cost:.3f} |")  # fmt: skip

    def per_task(c: str, key: str) -> dict[str, float]:
        out: dict[str, list[float]] = {}
        for r in by[c]:
            if r.get(key) is not None:
                out.setdefault(r["task"], []).append(r[key])
        return {t: statistics.median(v) for t, v in out.items()}

    for key in ("input_tokens", "first_input_tokens", "cost_usd"):
        a, b = per_task("core", key), per_task("full", key)
        common = sorted(set(a) & set(b))
        lower = sum(a[t] < b[t] for t in common)
        higher = sum(a[t] > b[t] for t in common)
        total = (sum(a[t] for t in common) / sum(b[t] for t in common) - 1) * 100
        print(
            f"core vs full, {key}: lower in {lower}, higher in {higher} of {len(common)} "
            f"tasks (sign test p={sign_test(lower, higher):.3f}); total {total:+.1f}%"
        )
    offered = {c: sorted({len(r["bitroot_tools"]) for r in by[c]}) for c in BITROOT_CONDITIONS}
    print(f"Bitroot tools offered per run: {offered}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--reps", type=int, default=REPS)
    r.add_argument("--only", nargs="*")
    p = sub.add_parser("report")
    p.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.work, args.out, args.reps, set(args.only) if args.only else None)
    else:
        report(args.file)


if __name__ == "__main__":
    main()
