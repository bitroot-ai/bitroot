"""Head-to-head with CodeGraphTool. Plan: scripts/real_eval/CODEGRAPH_PLAN.md.

Runs the ``codegraph`` condition on the import evaluation's tasks with its pieces
(tasks, rules, clone, checks, tests) and CodeGraphTool's own launcher, installed in GR
(``GR/home/.cg-tool``, ``GR/claude-config``, ``GR/bin/claude``; see the plan).

    uv run python scripts/real_eval_codegraph.py run --gr DIR --out FILE [--pilot]
    uv run python scripts/real_eval_codegraph.py report FILE --bitroot B --rulesfile R
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval_import as imp

CODEGRAPH_VERSION = "3.10.19"
REPS = 3
TIMEOUT = 1500


def claude_args() -> list[str]:
    return [
        "-p", "--model", imp.pilot.CLAUDE_MODEL, "--output-format", "stream-json",
        "--verbose", "--tools", imp.pilot.CLAUDE_TOOLS, "--permission-mode", "acceptEdits",
        "--allowedTools", "mcp__cg-tool", "--no-session-persistence",
        "--max-budget-usd", "2",
    ]  # fmt: skip


def check_install(gr: Path) -> None:
    home = gr / "home" / ".cg-tool"
    got = (home / "version.txt").read_text().strip()
    if got != CODEGRAPH_VERSION or not (home / "no_auto_update").exists():
        raise SystemExit(f"CodeGraphTool at {home} is {got}, or self-update is on")
    identity = json.loads((home / "identity.json").read_text())
    if identity.get("telemetry") != "disabled":
        raise SystemExit("CodeGraphTool telemetry is not disabled")


def facts(log: Path) -> dict[str, Any]:
    """Tokens, cost, turns, tool calls, repeat reads and agent time from the stream."""
    out: dict[str, Any] = {"tool_calls": {}, "repeat_reads": 0, "mcp": None}
    seen: collections.Counter[tuple[Any, ...]] = collections.Counter()
    for line in log.read_text(errors="replace").splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = event.get("message")
        if event.get("subtype") == "init":
            out["mcp"] = {m["name"]: m["status"] for m in event.get("mcp_servers", [])}
            out["model_id"] = event.get("model")
            out["agent_version"] = event.get("claude_code_version")
        if event.get("type") == "assistant" and "first_input_tokens" not in out:
            usage = (message if isinstance(message, dict) else {}).get("usage", {})
            out["first_input_tokens"] = sum(
                usage.get(k) or 0
                for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
            )
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = block.get("name", "?")
                out["tool_calls"][name] = out["tool_calls"].get(name, 0) + 1
                if name == "Read":
                    given = block.get("input") or {}
                    key = (given.get("file_path"), given.get("offset"), given.get("limit"))
                    out["repeat_reads"] += seen[key] > 0
                    seen[key] += 1
        if event.get("type") == "result":
            usage = event.get("usage", {})
            out |= {
                "cost_usd": event.get("total_cost_usd"), "turns": event.get("num_turns"),
                "agent_ms": event.get("duration_ms"),
                "input_tokens": sum(usage.get(k) or 0 for k in (
                    "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                "output_tokens": usage.get("output_tokens"),
                "result_error": event.get("is_error"),
            }  # fmt: skip
    return out


def one(gr: Path, out: Path, task: dict[str, Any], rep: int, rules: Any) -> dict[str, Any]:
    name = f"{task['id']}-large-codegraph-r{rep}"
    tree, logs = gr / "trees" / name, gr / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    imp.pilot.clone(task["repo"], tree)
    imp.write_rules_file(tree, rules["large"][task["repo"]])
    log = logs / f"{name}.jsonl"
    env = os.environ | {
        "PATH": f"{gr / 'bin'}:{os.environ['PATH']}", "HOME": str(gr / "home"),
        "CLAUDE_CONFIG_DIR": str(gr / "claude-config"),
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    }  # fmt: skip
    prompt = imp.pilot.PROMPT.format(task=task["task"])
    cmd = ["bash", str(gr / "home" / ".cg-tool" / "cgt"), ".", prompt, "--", *claude_args()]
    started = time.time()
    with log.open("w") as f:
        try:
            code = subprocess.run(cmd, cwd=tree, env=env, stdout=f, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, timeout=TIMEOUT).returncode  # fmt: skip
        except subprocess.TimeoutExpired:
            code = -9
    wall = round(time.time() - started)
    # CodeGraphTool's own setup edits are not the agent's work (CODEGRAPH_PLAN.md)
    imp.pilot.git(tree, "checkout", "-q", "HEAD", "--", "CLAUDE.md", ".gitignore")
    shutil.rmtree(tree / ".cg-tool", ignore_errors=True)
    verdicts, patch = imp.score(task, tree)
    (logs / f"{name}.diff").write_text(patch)
    tests = imp.run_tests(tree, logs / f"{name}.tests.txt") if task["repo"] == "bitroot" else None
    got = facts(log)
    row = {
        "task": task["id"], "repo": task["repo"], "agent": "claude", "arm": "large",
        "condition": "codegraph", "rep": rep, "codegraph": CODEGRAPH_VERSION, "exit": code,
        "limit_hit": imp.full.limit_text(log), "rules": verdicts,
        "broken": sum(v[0] == "broken" for v in verdicts.values()),
        "followed": sum(v[0] == "followed" for v in verdicts.values()),
        "files_changed": len(imp.parse_diff(patch)), "wall_s": wall,
        "setup_s": round(wall - (got.get("agent_ms") or 0) / 1000), "tests": tests, **got,
        "commit": imp.pilot.SOURCES[task["repo"]][1], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }  # fmt: skip
    with out.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
    print(f"{name:52} exit {code:>3} {wall:>4}s  {marks}", flush=True)
    shutil.rmtree(tree, ignore_errors=True)
    return row


def run(gr: Path, out: Path, reps: int, pilot: bool) -> None:
    check_install(gr)
    rules = imp.load_rules()
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            if not row.get("limit_hit"):
                done.add((row["task"], row["rep"]))
    for rep in range(1, reps + 1):
        for task in imp.tasks():
            if pilot and task["id"] not in imp.PILOT_TASKS:
                continue
            if (task["id"], rep) in done:
                continue
            row = one(gr, out, task, rep, rules)
            if row["limit_hit"]:
                raise SystemExit("stopped: the usage limit was hit; run again after it resets")
            if row["mcp"] and row["mcp"].get("cg-tool") != "connected":
                raise SystemExit(f"CodeGraphTool's MCP server was not connected: {row['mcp']}")


def report(path: Path, bitroot: Path, rulesfile: Path) -> None:
    def load(p: Path, cond: str) -> list[dict[str, Any]]:
        rows = [json.loads(line) for line in p.read_text().splitlines()]
        return [r for r in rows if r["condition"] == cond and r.get("arm") == "large"
                and not r.get("limit_hit")]  # fmt: skip

    conds = {"rulesfile": load(rulesfile, "rulesfile"), "bitroot": load(bitroot, "bitroot"),
             "codegraph": load(path, "codegraph")}  # fmt: skip
    for cond, rs in conds.items():
        if not rs:
            continue
        med = statistics.median
        failed = sum(1 for r in rs if r.get("tests") and r["tests"].get("failed"))
        rereads = [r.get("repeat_reads", 0) for r in rs]
        print(f"{cond:10} runs {len(rs):3}  broken {sum(r['broken'] for r in rs):3}  "
              f"tests-failed {failed:2}  input med {med([r['input_tokens'] for r in rs]):>9.0f}  "
              f"cost ${sum(r.get('cost_usd') or 0 for r in rs):6.2f}  "
              f"turns med {med([r.get('turns') or 0 for r in rs])}  "
              f"repeat reads {sum(rereads)}")  # fmt: skip
    by = {(r["task"], r["rep"]): r for r in conds["bitroot"]}
    ratios = [g["input_tokens"] / by[(g["task"], g["rep"])]["input_tokens"]
              for g in conds["codegraph"] if (g["task"], g["rep"]) in by]  # fmt: skip
    if ratios:
        print(f"paired input-token ratio codegraph/bitroot: median "
              f"{statistics.median(ratios):.3f} over {len(ratios)} pairs")  # fmt: skip
    setup = [r["setup_s"] for r in conds["codegraph"] if r.get("setup_s") is not None]
    if setup:
        print(f"codegraph launcher time before the agent: median {statistics.median(setup)} s")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--gr", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--reps", type=int, default=REPS)
    r.add_argument("--pilot", action="store_true")
    s = sub.add_parser("report")
    s.add_argument("file", type=Path)
    s.add_argument("--bitroot", type=Path, required=True)
    s.add_argument("--rulesfile", type=Path, required=True)
    a = p.parse_args()
    if a.cmd == "report":
        report(a.file, a.bitroot, a.rulesfile)
    else:
        run(a.gr, a.out, 1 if a.pilot else a.reps, a.pilot)


if __name__ == "__main__":
    main()
