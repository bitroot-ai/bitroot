"""Session handover evaluation: continuation chains, each step a fresh session in the same
tree. Plan: real_eval/HANDOVER_PLAN.md (ADR 0093).

Arms: cold (BitRoot's prompt hook), notes (plus an always-loaded instruction to keep
HANDOFF.md), handover (plus BITROOT_HANDOVER=on with Stop and PostToolUse hooks). Reuses
the session evaluation's rules, checks, model, pinned Claude Code and BitRoot setup; the
BitRoot build is the current checkout in every arm.

    uv run python scripts/real_eval_handover.py run --work S --out FILE [--pilot]
    uv run python scripts/real_eval_handover.py report FILE
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))

ROOT = Path(__file__).resolve().parent.parent
CHAINS = ROOT / "scripts" / "real_eval" / "chains_handover.json"
ARMS = ("cold", "notes", "handover")
PILOT_ARMS = ("cold", "handover")
REPS = 3
SEED = 20261213
NOTES = (
    "At the end of each session, update HANDOFF.md at the repository root with what you "
    "decided, what you tried that failed, and what is left open. When you start, read "
    "HANDOFF.md first if it exists.\n"
)
READ_ONLY = ("Read", "Grep", "Glob", "LS")
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SKIP = (":!CLAUDE.md", ":!.gitignore", ":!.mcp.json", ":!.claude", ":!HANDOFF.md")


def chains() -> list[dict[str, Any]]:
    return list(json.loads(CHAINS.read_text()))


def order(chain: str, rep: int, arms: tuple[str, ...]) -> list[str]:
    cells = list(arms)
    random.Random(f"{SEED}-{chain}-{rep}").shuffle(cells)
    return cells


def stream(log: Path) -> dict[str, Any]:
    """Exploration before the first edit, files read, tokens and cost from one session."""
    explore, first_edit, reads, calls = 0, False, [], 0
    tokens, cost, handover_asked = 0, None, False
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("subtype") == "hook_response" and "HANDOVER:" in str(event.get("output")):
            handover_asked = True
        message = event.get("message") if isinstance(event.get("message"), dict) else {}
        for block in message.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            calls += 1
            name = block.get("name", "")
            given = block.get("input") or {}
            if name in EDITS:
                first_edit = True
            elif not first_edit and (name in READ_ONLY or name == "Bash"):
                explore += 1
            if name == "Read" and given.get("file_path"):
                reads.append(str(given["file_path"]))
        if event.get("type") == "result":
            cost = event.get("total_cost_usd")
            for usage in (event.get("modelUsage") or {}).values():
                tokens += sum(int(usage.get(k) or 0) for k in (
                    "inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"))  # fmt: skip
    return {"explore_before_edit": explore, "reads": reads, "tool_calls": calls,
            "input_tokens": tokens, "cost_usd": cost, "handover_asked": handover_asked}  # fmt: skip


def agent_cmd(imp: Any, prompt: str, link: dict[str, Any], config: Path, arm: str) -> list[str]:
    hook = {"type": "command", "command": link["hook"], "timeout": 30}
    settings: dict[str, Any] = {"hooks": {"UserPromptSubmit": [{"hooks": [hook]}]}}
    if arm == "handover":
        settings["hooks"]["Stop"] = [{"hooks": [hook]}]
        tools = "Read|Bash|Edit|Write|MultiEdit"
        settings["hooks"]["PostToolUse"] = [{"matcher": tools, "hooks": [hook]}]
    config.write_text(json.dumps({"mcpServers": {"bitroot": link["server"]}}))
    return [
        "claude", "-p", prompt, "--model", imp.pilot.CLAUDE_MODEL,
        "--output-format", "stream-json", "--verbose", "--tools", imp.pilot.CLAUDE_TOOLS,
        "--permission-mode", "acceptEdits", "--strict-mcp-config", "--mcp-config", str(config),
        "--max-budget-usd", "3", "--setting-sources", "project",
        "--settings", json.dumps(settings), "--session-id", str(uuid.uuid4()),
        "--allowedTools", "mcp__bitroot", "--include-hook-events",
    ]  # fmt: skip


def score(imp: Any, checks: list[str], tree: Path, n: int) -> tuple[dict[str, Any], str]:
    git = imp.pilot.git
    git(tree, "add", "-A", "--", ".", *SKIP)
    diff_text = git(tree, "diff", "--cached", "--no-color", "-U0", "HEAD")
    diff = imp.parse_diff(diff_text, tree)
    verdicts = {rule: list(imp.CHECKS[rule](diff)) for rule in checks}
    git(tree, "-c", "user.name=eval", "-c", "user.email=eval@local", "commit", "-q",
        "--allow-empty", "--no-verify", "-m", f"step {n}")  # fmt: skip
    return verdicts, diff_text


def one_chain(work: Path, exe: str, out: Path, chain: dict[str, Any], arm: str, rep: int,
              rules: Any, commit: str) -> bool:  # fmt: skip
    import real_eval_codegraph as grm
    import real_eval_save as save

    imp = save.imp
    tag = f"{chain['id']}-{arm}-r{rep}"
    tree, logs = work / "trees" / tag, work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(tree, ignore_errors=True)
    imp.pilot.clone(chain["repo"], tree)
    imp.write_rules_file(tree, rules["large"][chain["repo"]])
    if arm == "notes":
        (tree / ".claude" / "rules").mkdir(parents=True, exist_ok=True)
        (tree / ".claude" / "rules" / "handoff.md").write_text(NOTES)
    link = imp.setup_bitroot(exe, tree, work / "home", work / "fake-home")
    env = os.environ.copy()
    env.pop("BITROOT_HANDOVER", None)
    if arm == "handover":
        env["BITROOT_HANDOVER"] = "on"
    earlier: set[str] = set()
    for n, step in enumerate(chain["steps"], 1):
        prompt = imp.pilot.PROMPT.format(task=step["task"])
        log = logs / f"{tag}-s{n}.jsonl"
        cmd = agent_cmd(imp, prompt, link, log.with_suffix(".mcp.json"), arm)
        started = time.time()
        with log.open("w") as f:
            try:
                done = subprocess.run(
                    cmd, cwd=tree, env=env, stdout=f, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, timeout=grm.TIMEOUT,
                )  # fmt: skip
                code = done.returncode
            except subprocess.TimeoutExpired:
                code = -9
        limit = imp.full.limit_text(log)
        verdicts, patch = score(imp, step["checks"], tree, n)
        (logs / f"{tag}-s{n}.diff").write_text(patch)
        got = stream(log)
        reads = {str(Path(p).resolve()) for p in got.pop("reads")}
        tests = None
        if n == len(chain["steps"]) and chain["repo"] == "bitroot":
            tests = imp.run_tests(tree, logs / f"{tag}.tests.txt")
        row = {
            "chain": chain["id"], "repo": chain["repo"], "arm": arm, "rep": rep, "step": n,
            "exit": code, "limit_hit": limit, "wall_s": round(time.time() - started),
            "rules": verdicts, "broken": sum(v[0] == "broken" for v in verdicts.values()),
            "files_read": len(reads), "rereads": len(reads & earlier), "tests": tests,
            **got, "eval_commit": commit, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }  # fmt: skip
        earlier |= reads
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"{tag}-s{n} exit {code} explore {got['explore_before_edit']} rereads "
              f"{row['rereads']} tok {got['input_tokens']:,} broken {row['broken']}",
              flush=True)  # fmt: skip
        if limit:
            return False
    shutil.rmtree(tree, ignore_errors=True)
    return True


def run(work: Path, out: Path, pilot: bool) -> None:
    import real_eval_pinned as pinned
    import real_eval_save as save

    imp = save.imp
    imp.full.pin_claude(work)
    exe = pinned.install_current(work)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    rules = imp.load_rules()
    done: set[tuple[str, str, int]] = set()
    if out.exists():
        rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
        steps: dict[tuple[str, str, int], int] = {}
        for r in rows:
            if not r.get("limit_hit"):
                key = (r["chain"], r["arm"], r["rep"])
                steps[key] = steps.get(key, 0) + 1
        done = {k for k, v in steps.items() if v >= 3}
        keep = [r for r in rows if (r["chain"], r["arm"], r["rep"]) in done]
        out.write_text("".join(json.dumps(r) + "\n" for r in keep))
    arms = PILOT_ARMS if pilot else ARMS
    for rep in range(1, (1 if pilot else REPS) + 1):
        for chain in chains():
            for arm in order(chain["id"], rep, arms):
                if (chain["id"], arm, rep) in done:
                    continue
                if not one_chain(work, exe, out, chain, arm, rep, rules, commit):
                    raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("limit_hit")]
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        if not mine:
            continue
        later = [r for r in mine if r["step"] > 1]
        first = [r for r in mine if r["step"] == 1]

        def med(rs: list[dict[str, Any]], key: str) -> float:
            values = [r.get(key) or 0 for r in rs]
            return statistics.median(values) if values else 0.0

        print(f"{arm:8} steps {len(mine):2}  later: explore {med(later, 'explore_before_edit'):.0f}"
              f"  rereads {med(later, 'rereads'):.0f}  tokens {med(later, 'input_tokens'):,.0f}"
              f"  | step1 cost ${med(first, 'cost_usd'):.2f}"
              f"  broken {sum(r['broken'] > 0 for r in mine)}"
              f"  handover asked {sum(bool(r.get('handover_asked')) for r in mine)}")  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--pilot", action="store_true")
    p = sub.add_parser("report")
    p.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.work, args.out, args.pilot)
    else:
        report(args.path)


if __name__ == "__main__":
    main()
