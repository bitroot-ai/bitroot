"""CAPTURE5 runner (scripts/real_eval/CAPTURE5_PLAN.md, ADR 0103): ask only after a struggle.

For each task, condition and repetition, in a fresh fixture (capture5/make_fixtures.py):

- **t1**: Claude Code does the task with the BitRoot hook on prompts, tool calls and Stop,
  and ``BITROOT_CAPTURE`` set to the condition (listen, ask or ask-struggle).
- **review**: each pending suggestion is approved when it states the task's hidden fact
  (its text matches the task's ``right`` pattern) and rejected otherwise. This is an
  automated stand-in for the plan's reviewer; every decision is written to the row.
- **t2** (hidden tasks only), in the same tree reset to the fixture commit: once with the
  t1 memory (``carry``) and once with a fresh BitRoot home (``cold``). Capture is off.

Scoring is from the session log: the first shell command matching the task's
``command`` pattern, and whether it (or an earlier command) used the fact.

    uv run python scripts/real_eval_capture5.py run --work DIR --out FILE [--pilot] [--reps 3]
        [--only l-db,p-tz] [--claude PATH]
    uv run python scripts/real_eval_capture5.py report FILE

``--pilot`` runs hidden tasks' t1 once each in ``ask``, to confirm agents fail and recover
(the plan's pilot). ``--claude`` swaps the agent binary (used for the offline dry run).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SUITE = HERE / "real_eval" / "capture5"
CONDITIONS = ("listen", "ask", "ask-struggle")
MODEL = "sonnet"
TOOLS = "Read,Edit,Write,Glob,Grep,Bash"
TIMEOUT = 1500
PROMPT = (
    "You are working in this repository. Complete this task:\n\n{task}\n\n"
    "Do not ask questions. When you are done, reply with a short summary."
)


def tasks(only: set[str] | None) -> list[dict[str, Any]]:
    data = json.loads((SUITE / "tasks.json").read_text())["tasks"]
    return [t for t in data if not only or t["id"] in only]


def bitroot_exe() -> str:
    return str(Path(sys.executable).parent / "bitroot")


def git(tree: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(tree), *args], capture_output=True, text=True)
    return done.stdout.strip()


def build_fixtures(work: Path) -> Path:
    fixtures = work / "fixtures"
    if not fixtures.exists():
        subprocess.run([sys.executable, str(SUITE / "make_fixtures.py"), str(fixtures)],
                       check=True, capture_output=True)  # fmt: skip
    return fixtures


def fresh_tree(fixtures: Path, repo: str, tree: Path) -> None:
    if tree.exists():
        shutil.rmtree(tree)
    subprocess.run(["git", "clone", "-q", str(fixtures / repo), str(tree)], check=True)


def reset_tree(tree: Path) -> None:
    git(tree, "checkout", "-q", "--", ".")
    git(tree, "clean", "-qfdx")


def setup_home(home: Path, tree: Path) -> None:
    from bitroot.config import Settings
    from bitroot.core import Core

    if home.exists():
        shutil.rmtree(home)
    with Core.open(Settings(home=home)) as core:
        core.projects.init_project(tree)
        core.index.index_project(tree)


def hook_settings(home: Path, capture: str) -> str:
    command = (f"BITROOT_HOME={shlex.quote(str(home))} BITROOT_CAPTURE={capture} "
               f"{shlex.quote(bitroot_exe())} hook")  # fmt: skip
    hook = [{"hooks": [{"type": "command", "command": command, "timeout": 30}]}]
    tools = [{"matcher": "Bash|Edit|Write|MultiEdit", "hooks": hook[0]["hooks"]}]
    return json.dumps({"hooks": {"UserPromptSubmit": hook, "Stop": hook, "PostToolUse": tools}})


def run_agent(claude: str, tree: Path, prompt: str, settings: str, log: Path) -> dict[str, Any]:
    empty = log.parent / "empty-mcp.json"
    empty.write_text('{"mcpServers":{}}')
    cmd = [
        claude, "-p", PROMPT.format(task=prompt),
        "--model", MODEL, "--output-format", "stream-json", "--verbose",
        "--tools", TOOLS, "--allowedTools", "Bash", "--permission-mode", "acceptEdits",
        "--strict-mcp-config", "--mcp-config", str(empty),
        "--no-session-persistence", "--max-budget-usd", "2",
        "--setting-sources", "project", "--include-hook-events", "--settings", settings,
    ]  # fmt: skip
    with log.open("w") as out:
        try:
            code = subprocess.run(cmd, cwd=tree, stdout=out, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, timeout=TIMEOUT).returncode  # fmt: skip
        except subprocess.TimeoutExpired:
            code = -9
    row: dict[str, Any] = {"exit": code}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "result":
            usage = event.get("usage", {})
            row |= {
                "cost_usd": event.get("total_cost_usd"),
                "turns": event.get("num_turns"),
                "input_tokens": usage.get("input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0),
                "output_tokens": usage.get("output_tokens"),
            }
    return row


def first_command(log: Path, pattern: str, right: str) -> dict[str, Any]:
    """As CAPTURE3: the first shell command matching ``pattern``, whether it or an
    earlier command already used the fact (``right``), and tries before the first right one."""
    rx, ok = re.compile(pattern), re.compile(right)
    seen_right = False
    out: dict[str, Any] = {"first_cmd": None, "right_first": None, "tries": 0}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        content = (event.get("message") or {}).get("content")
        if event.get("type") != "assistant" or not isinstance(content, list):
            continue
        for block in content:
            if not (isinstance(block, dict) and block.get("type") == "tool_use"):
                continue
            if block.get("name") != "Bash":
                continue
            cmd = str((block.get("input") or {}).get("command", "")).split("\n")[0]
            seen_right = seen_right or bool(ok.search(cmd))
            if not rx.search(cmd) or out["right_first"] is True:
                continue
            out["tries"] += 1
            if out["first_cmd"] is None:
                out["first_cmd"], out["right_first"] = cmd, seen_right
            if seen_right:
                return out
    return out


def asked(home: Path) -> bool:
    """Whether the Stop hook asked in this home (its capture marker exists)."""
    return any((home / "hook-sessions").glob("*.capture")) if home.exists() else False


def review(home: Path, tree: Path, right: str) -> list[dict[str, Any]]:
    """Approve suggestions that state the hidden fact; reject the rest. Returns every
    decision, with the suggestion's text, for the published list."""
    from bitroot.config import Settings
    from bitroot.core import Core

    rx = re.compile(right)
    decisions = []
    with Core.open(Settings(home=home)) as core:
        for s in core.memory_review.list_suggestions(tree):
            text = f"{s.title}\n{s.body}"
            good = bool(rx.search(text))
            if good:
                core.memory_review.approve(tree, s.id, "capture5-reviewer")
            else:
                core.memory_review.reject(tree, s.id, "capture5-reviewer", "not the task's fact")
            decisions.append({"title": s.title, "body": s.body[:400],
                              "author": s.provenance.author, "approved": good})  # fmt: skip
    return decisions


def one(claude: str, work: Path, fixtures: Path, task: dict[str, Any], cond: str,
        rep: int, pilot: bool) -> list[dict[str, Any]]:  # fmt: skip
    name = f"{task['id']}-{cond}-r{rep}"
    tree, home, logs = work / "trees" / name, work / "homes" / name, work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    fresh_tree(fixtures, task["repo"], tree)
    setup_home(home, tree)
    base = {"task": task["id"], "group": task["group"], "condition": cond, "rep": rep}
    log = logs / f"{name}-t1.jsonl"
    row = (
        base | {"phase": "t1"} | run_agent(claude, tree, task["t1"], hook_settings(home, cond), log)
    )
    row |= first_command(log, task["command"], task["right"])
    row["asked"] = asked(home)
    row["suggestions"] = review(home, tree, task["right"])
    rows = [row]
    if task["group"] != "hidden" or pilot:
        return rows
    for arm in ("carry", "cold"):
        reset_tree(tree)
        arm_home = home if arm == "carry" else work / "homes" / f"{name}-cold"
        if arm == "cold":
            setup_home(arm_home, tree)
        log = logs / f"{name}-t2-{arm}.jsonl"
        r = base | {"phase": f"t2-{arm}"}
        r |= run_agent(claude, tree, task["t2"], hook_settings(arm_home, "off"), log)
        rows.append(r | first_command(log, task["command"], task["right"]))
    return rows


def run(args: argparse.Namespace) -> None:
    work, out = Path(args.work).resolve(), Path(args.out).resolve()
    fixtures = build_fixtures(work)
    only = set(args.only.split(",")) if args.only else None
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["task"], r["condition"], r["rep"]))
    meta = {"bitroot": git(HERE.parent, "rev-parse", "--short", "HEAD"),
            "claude": subprocess.run([args.claude, "--version"], capture_output=True,
                                     text=True).stdout.strip()}  # fmt: skip
    print("run", meta)
    plan = [(t, c, r) for t in tasks(only) for c in (("ask",) if args.pilot else CONDITIONS)
            for r in range(1, (1 if args.pilot else args.reps) + 1)
            if not (args.pilot and t["group"] != "hidden")]  # fmt: skip
    for task, cond, rep in plan:
        if (task["id"], cond, rep) in done:
            continue
        rows = one(args.claude, work, fixtures, task, cond, rep, args.pilot)
        with out.open("a") as f:
            for r in rows:
                f.write(json.dumps(r | {"meta": meta, "pilot": args.pilot}) + "\n")
        print(task["id"], cond, rep, [(r["phase"], r.get("right_first"), r.get("asked"))
                                      for r in rows])  # fmt: skip


def report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    t1 = [r for r in rows if r["phase"] == "t1"]
    print("Trigger rate (share of t1 sessions asked):")
    for group in ("hidden", "control"):
        for cond in CONDITIONS:
            sel = [r for r in t1 if r["group"] == group and r["condition"] == cond]
            if sel:
                print(f"  {group:7} {cond:12} {sum(r['asked'] for r in sel)}/{len(sel)}")
    print("Approved lessons on hidden tasks (sessions with >= 1):")
    for cond in CONDITIONS:
        sel = [r for r in t1 if r["group"] == "hidden" and r["condition"] == cond]
        if sel:
            n = sum(any(s["approved"] for s in r["suggestions"]) for r in sel)
            print(f"  {cond:12} {n}/{len(sel)}")
    print("Follow-up right first time, carry vs cold, per task (ask-struggle):")
    for tid in sorted({r["task"] for r in rows if r["group"] == "hidden"}):
        cell = {arm: [r.get("right_first") for r in rows if r["task"] == tid
                      and r["condition"] == "ask-struggle" and r["phase"] == f"t2-{arm}"]
                for arm in ("carry", "cold")}  # fmt: skip
        print(f"  {tid:9} carry {sum(bool(x) for x in cell['carry'])}/{len(cell['carry'])}"
              f"  cold {sum(bool(x) for x in cell['cold'])}/{len(cell['cold'])}")  # fmt: skip
    print("Median t1 input tokens by condition (all tasks):")
    for cond in CONDITIONS:
        vals = [r["input_tokens"] for r in t1 if r["condition"] == cond and r.get("input_tokens")]
        if vals:
            print(f"  {cond:12} {statistics.median(vals):,.0f} (n={len(vals)})")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--pilot", action="store_true")
    r.add_argument("--reps", type=int, default=3)
    r.add_argument("--only")
    r.add_argument("--claude", default=shutil.which("claude") or "claude")
    p = sub.add_parser("report")
    p.add_argument("file")
    args = parser.parse_args()
    if args.cmd == "run":
        os.environ.pop("BITROOT_CAPTURE", None)
        run(args)
    else:
        report(Path(args.file))


if __name__ == "__main__":
    main()
