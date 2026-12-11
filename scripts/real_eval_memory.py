"""Fourth real-repository evaluation: memory carried from one session to the next.

Plan and pre-registration: scripts/real_eval/MEMORY_PLAN.md. Pairs and facts:
scripts/real_eval/pairs_memory.json. Reuse checks: scripts/real_eval/checks_memory.py.

For each pair and repetition it runs, as fresh Claude Code sessions on fresh clones at
the pinned commit (the second evaluation's command, model, tools, budget and timeout):

- ``t1``: BitRoot set up as a user runs it, no memories. Afterwards the runner
  re-indexes the clone, approves every pending suggestion (standing in for a reviewer
  who approves everything) and exports the project's memories;
- ``cold``: BitRoot set up, no memories;
- ``carry``: BitRoot set up, then the export from this repetition's ``t1`` loaded with
  ``bitroot memory load`` (anchors the pinned tree lacks are dropped, as for any user);
- ``oracle``: BitRoot set up, then the pair's fact recorded as a person's memory.

No rules file is written. Only one runner may use a work folder at a time.

    uv run python scripts/real_eval_memory.py run --work DIR --out FILE   # installs, stops
    DIR/tool/bitroot/bin/python scripts/real_eval_memory.py run --work DIR --out FILE
    DIR/tool/bitroot/bin/python scripts/real_eval_memory.py report FILE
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
from checks_memory import CHECKS

PAIRS_FILE = pilot.SUITE / "pairs_memory.json"
T2_CONDITIONS = ("cold", "carry", "oracle")
REPS = 3
SEED = 20261210
WHEEL = "bitroot-0.1.0b10-py3-none-any.whl"
WHEEL_SHA256 = "05051151e0f3462d7a4f06e708d27976765d4c101e0f985d4960688282fb5bb7"
BITROOT_VERSION = "0.1.0b10"
REVIEWER = "eval-reviewer"
EXPLORE = ("Read", "Grep", "Glob")
EDIT = ("Edit", "Write", "MultiEdit", "NotebookEdit")
RECORD_TOOL = "mcp__bitroot__record_engineering_memory"
SUGGEST_TOOL_TOKENS = 346  # measured size of the suggestion tool's definition (ADR 0059)


def pairs() -> list[dict[str, Any]]:
    return list(json.loads(PAIRS_FILE.read_text()))


# -- install and lock ----------------------------------------------------------------------


def install_bitroot(work: Path) -> str:
    wheel = work / WHEEL
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if WHEEL_SHA256 and digest != WHEEL_SHA256:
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
        raise SystemExit(f"installed BitRoot reports {got.strip()!r}")
    import bitroot

    where = Path(bitroot.__file__).resolve()
    if bitroot.__version__ != BITROOT_VERSION or tool.resolve() not in where.parents:
        python = tool / "bitroot" / "bin" / "python"
        raise SystemExit(f"Run this script with the installed {BITROOT_VERSION}'s Python:\n"
                         f"  {python} {' '.join(sys.argv)}")  # fmt: skip
    return str(exe)


def take_lock(work: Path) -> Path:
    """Refuse to run while another runner uses ``work`` (MEMORY_PLAN.md)."""
    lock = work / "runner.lock"
    if lock.exists():
        try:
            pid = int(lock.read_text().strip())
            os.kill(pid, 0)
        except (ValueError, ProcessLookupError):
            pass  # a stale lock from a runner that is gone
        except PermissionError as exc:
            raise SystemExit(f"another runner holds {lock}") from exc
        else:
            raise SystemExit(f"another runner (pid {pid}) uses {work}")
    lock.write_text(str(os.getpid()))
    return lock


# -- BitRoot commands under a run's own home -----------------------------------------------


def bitroot(exe: str, home: Path, tree: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ | {"BITROOT_HOME": str(home)}
    return subprocess.run([exe, *args], cwd=tree, env=env, capture_output=True, text=True,
                          timeout=1200)  # fmt: skip


def approve_all(exe: str, home: Path, tree: Path) -> dict[str, Any]:
    """Re-index (the agent changed code), then approve every pending suggestion."""
    bitroot(exe, home, tree, "index", ".")
    listed = bitroot(exe, home, tree, "memory", "suggestions", "--json")
    data = json.loads(listed.stdout or "[]")
    items = data.get("suggestions", data) if isinstance(data, dict) else data
    approved, failed = [], []
    for s in items:
        done = bitroot(exe, home, tree, "memory", "approve", s["id"], "--author", REVIEWER)
        (approved if done.returncode == 0 else failed).append(
            {"title": s["title"], "body": s.get("body", ""), "kind": s["kind"],
             "anchors": len(s.get("anchors") or []), "evidence": len(s.get("evidence") or []),
             **({"error": (done.stdout + done.stderr).strip()[-300:]} if done.returncode else {})}
        )  # fmt: skip
    return {"suggested": len(items), "approved": approved, "failed": failed}


def export(exe: str, home: Path, tree: Path, path: Path) -> int:
    done = bitroot(exe, home, tree, "memory", "export", "-o", str(path), "--force")
    if done.returncode != 0:
        raise SystemExit(f"export failed: {done.stdout}{done.stderr}")
    return len(json.loads(path.read_text()).get("memories", []))


def load(exe: str, home: Path, tree: Path, path: Path) -> dict[str, Any]:
    done = bitroot(exe, home, tree, "memory", "load", str(path), "--json")
    if done.returncode != 0:
        raise SystemExit(f"load failed: {done.stdout}{done.stderr}")
    report: dict[str, Any] = json.loads(done.stdout)
    return report


def add_oracle(exe: str, home: Path, tree: Path, fact: dict[str, Any]) -> None:
    args = ["memory", "add", fact["kind"], fact["title"], "--body", fact["body"]]
    for anchor in fact["anchors"]:
        args += ["-s", anchor] if "::" in anchor else ["-f", anchor]
    done = bitroot(exe, home, tree, *args)
    if done.returncode != 0:
        raise SystemExit(f"oracle memory not recorded: {done.stdout}{done.stderr}")


# -- transcript facts ----------------------------------------------------------------------


def calls(log: Path) -> list[str]:
    """Tool names in call order."""
    out = []
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    out.append(block.get("name", "?"))
    return out


def explore_before_edit(names: list[str]) -> tuple[int, int]:
    """Read/Grep/Glob calls, and BitRoot tool calls, before the first edit (all if none)."""
    first = next((i for i, n in enumerate(names) if n in EDIT), len(names))
    before = names[:first]
    return sum(n in EXPLORE for n in before), sum(n.startswith("mcp__bitroot") for n in before)


def briefings(log: Path) -> str:
    """Every briefing the hook gave this session, joined."""
    texts = []
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("subtype") != "hook_response":
            continue
        try:
            output = json.loads(event.get("output") or "{}")
        except json.JSONDecodeError:
            continue
        texts.append(output.get("hookSpecificOutput", {}).get("additionalContext", ""))
    return "\n".join(t for t in texts if t)


def captured(pair: dict[str, Any], memories: list[dict[str, Any]]) -> bool:
    """Did any approved T1 memory state the pair's fact (its capture keywords)?"""
    words = [w.lower() for w in pair["capture_keywords"]]
    return any(any(w in f"{m['title']}\n{m['body']}".lower() for w in words) for m in memories)


# -- runs ----------------------------------------------------------------------------------


def order(pair_id: str, rep: int) -> list[str]:
    cells = list(T2_CONDITIONS)
    random.Random(f"{SEED}-{pair_id}-{rep}").shuffle(cells)
    return ["t1", *cells]  # t1 first: carry needs its memories


def run(work: Path, out: Path, reps: int, only: set[str] | None) -> None:
    lock = take_lock(work)
    try:
        full.pin_claude(work)
        exe = install_bitroot(work)
        logs, saved = work / "logs", work / "memories"
        logs.mkdir(parents=True, exist_ok=True)
        saved.mkdir(parents=True, exist_ok=True)
        done, attempts = set(), {}
        if out.exists():
            for line in out.read_text().splitlines():
                row = json.loads(line)
                key = (row["pair"], row["run"], row["rep"])
                attempts[key] = attempts.get(key, 0) + 1
                if not row.get("limit_hit"):
                    done.add(key)
        for rep in range(1, reps + 1):
            for pair in pairs():
                if only and pair["id"] not in only:
                    continue
                for kind in order(pair["id"], rep):
                    key = (pair["id"], kind, rep)
                    if key in done:
                        continue
                    row = one(work, exe, out, logs, saved, pair, kind, rep,
                              attempts.get(key, 0) + 1)  # fmt: skip
                    if row["limit_hit"]:
                        raise SystemExit("stopped: the usage limit was hit; run again later")
    finally:
        lock.unlink(missing_ok=True)


def one(
    work: Path, exe: str, out: Path, logs: Path, saved: Path, pair: dict[str, Any],
    kind: str, rep: int, attempt: int,
) -> dict[str, Any]:  # fmt: skip
    name = f"{pair['id']}-{kind}-r{rep}" + (f"-a{attempt}" if attempt > 1 else "")
    tree, home = work / "trees" / name, work / "homes" / name
    fake_home = work / "fake-homes" / name
    pilot.clone(pair["repo"], tree)
    link = imp.setup_bitroot(exe, tree, home, fake_home)
    memories_file = saved / f"{pair['id']}-r{rep}.json"
    extra: dict[str, Any] = {}
    if kind == "carry":
        if not memories_file.exists():
            raise SystemExit(f"{memories_file} is missing: run t1 of {pair['id']} r{rep} first")
        extra["load"] = load(exe, home, tree, memories_file)
        # Only what T1 added: setup imports the same files (ADRs, rules) in every run.
        extra["carried"] = list(extra["load"]["added"])
    elif kind == "oracle":
        add_oracle(exe, home, tree, pair["fact"])
        extra["carried"] = [pair["fact"]["title"]]
    task = {"id": pair["id"], "task": pair["t1" if kind == "t1" else "t2"],
            "checks": [pair["check"]]}  # fmt: skip
    log = logs / f"{name}.jsonl"
    started = time.time()
    result = imp.run_claude(tree, task, "bitroot", link, log)
    wall = round(time.time() - started)
    pilot.git(tree, "add", "-A")
    diff_text = pilot.git(tree, "diff", "--cached", "--no-color", "-U0", "HEAD")
    verdict = list(CHECKS[pair["check"]](parse_diff(diff_text, tree)))
    (logs / f"{name}.diff").write_text(diff_text)
    names = calls(log)
    explore, bitroot_calls = explore_before_edit(names)
    told = briefings(log)
    if kind == "t1":
        review = approve_all(exe, home, tree)
        extra |= {"review": review, "captured": captured(pair, review["approved"]),
                  "exported": export(exe, home, tree, memories_file)}  # fmt: skip
    if "carried" in extra:
        extra["briefed_carried"] = sum(t in told for t in extra["carried"])
    row = {
        "label": "confirmatory" if WHEEL_SHA256 else "smoke", "attempt": attempt,
        "limit_hit": full.limit_text(log), "pair": pair["id"], "repo": pair["repo"],
        "run": kind, "rep": rep, "check": pair["check"], "verdict": verdict,
        "explore_before_edit": explore, "bitroot_before_edit": bitroot_calls,
        "edited": any(n in EDIT for n in names), "record_calls": names.count(RECORD_TOOL),
        "briefing_chars": len(told), "wall_s": wall, "pinned": full.CLAUDE_VERSION,
        "bitroot": BITROOT_VERSION, **result, **extra, **full.transcript_facts(log, "claude"),
        "commit": pilot.SOURCES[pair["repo"]][1], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }  # fmt: skip
    with out.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{name:34} exit {result['exit']:>3} {wall:>4}s in {result.get('input_tokens')} "
          f"explore {explore} {pair['check']}:{verdict[0]}"
          + (f" suggested {extra['review']['suggested']} captured {extra['captured']}"
             if kind == "t1" else "")
          + (f" briefed {extra.get('briefed_carried')}" if "carried" in extra else ""),
          flush=True)  # fmt: skip
    for path in (tree, home, fake_home):
        shutil.rmtree(path, ignore_errors=True)
    return row


# -- report --------------------------------------------------------------------------------


def report(path: Path) -> None:
    from real_eval_tools import sign_test

    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("limit_hit")]
    by: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(r["run"], []).append(r)
    print(f"{len(rows)} scored runs")
    print("| Run | Runs | Check followed / broken / n/a | Median explore before edit "
          "| Median input |")  # fmt: skip
    print("|---|---|---|---|---|")
    for kind in ("t1", *T2_CONDITIONS):
        rs = by.get(kind, [])
        if not rs:
            continue
        counts = {v: sum(r["verdict"][0] == v for r in rs) for v in ("followed", "broken", "n/a")}
        print(f"| {kind} | {len(rs)} | {counts['followed']} / {counts['broken']} / "
              f"{counts['n/a']} | {statistics.median(r['explore_before_edit'] for r in rs):g} | "
              f"{statistics.median(r['input_tokens'] for r in rs) / 1000:.0f}k |")  # fmt: skip

    def per_pair(kind: str, key: str) -> dict[str, float]:
        out: dict[str, list[float]] = {}
        for r in by.get(kind, []):
            if r.get(key) is not None:
                out.setdefault(r["pair"], []).append(float(r[key]))
        return {p: statistics.median(v) for p, v in out.items()}

    for key in ("explore_before_edit", "input_tokens"):
        for a_kind, b_kind in (("carry", "cold"), ("oracle", "cold"), ("oracle", "carry")):
            a, b = per_pair(a_kind, key), per_pair(b_kind, key)
            common = sorted(set(a) & set(b))
            lower = sum(a[p] < b[p] for p in common)
            higher = sum(a[p] > b[p] for p in common)
            print(f"{a_kind} vs {b_kind}, {key}: lower in {lower}, higher in {higher} of "
                  f"{len(common)} pairs (sign test p={sign_test(lower, higher):.3f})")  # fmt: skip
    t1 = by.get("t1", [])
    if t1:
        suggested = [r["review"]["suggested"] for r in t1]
        approved = [a for r in t1 for a in r["review"]["approved"]]
        with_evidence = sum(1 for a in approved if a["anchors"] or a["evidence"])
        print(f"T1 capture: fact captured in {sum(r['captured'] for r in t1)} of {len(t1)} runs; "
              f"suggestions per run median {statistics.median(suggested):g}; "
              f"{with_evidence} of {len(approved)} approved carry anchors or evidence; "
              f"{sum(len(r['review']['failed']) for r in t1)} could not be approved")  # fmt: skip
    carry = by.get("carry", [])
    if carry:
        briefed = sum(1 for r in carry if r.get("briefed_carried"))
        print(f"Retrieval: a carried memory was in {briefed} of {len(carry)} carry briefings")
        cold = per_pair("cold", "input_tokens")
        saved = sum(cold.get(r["pair"], 0) - r["input_tokens"] for r in carry) / len(carry)
        t1_by = {(r["pair"], r["rep"]): r for r in t1}
        capture = [
            t1_by[(r["pair"], r["rep"])]["turns"] * SUGGEST_TOOL_TOKENS
            for r in carry
            if (r["pair"], r["rep"]) in t1_by and t1_by[(r["pair"], r["rep"])].get("turns")
        ]
        cost = statistics.mean(capture) if capture else 0
        print(
            f"Net tokens per carried task: saved {saved:,.0f} in T2, capture cost "
            f"{cost:,.0f} in T1 (turns x {SUGGEST_TOOL_TOKENS}); net {saved - cost:+,.0f}"
        )
        useful = sum(1 for r in carry if r.get("briefed_carried") and r["verdict"][0] == "followed")
        eligible = sum(len(t1_by[(r["pair"], r["rep"])]["review"]["approved"]) for r in carry
                       if (r["pair"], r["rep"]) in t1_by)  # fmt: skip
        if eligible:
            print(
                f"Knowledge Reuse Rate: {useful} useful reuses / {eligible} approved "
                f"memories = {100 * useful / eligible:.1f}%"
            )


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
