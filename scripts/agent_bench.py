"""Does Bitroot help a coding agent? Paired runs of real past tasks (ADR 0024).

For each task (a past commit: its message is the task, the commit before it is the
starting point) Claude Code runs twice in a fresh worktree, once without and once with
the Bitroot MCP server. Both runs get the same prompt, model and file tools (no shell,
no network). Measured per run: cost, tokens, turns, wall time, tool calls, files read,
and how the files it edited compare with the files the real commit changed.

Source repositories are cloned into the work directory; they are never written to.

    uv run python scripts/agent_bench.py select REPO --n 12 --work DIR
    uv run python scripts/agent_bench.py run --work DIR [--only TASK_ID] [--model sonnet]
    uv run python scripts/agent_bench.py report --work DIR
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from bitroot.scanner.languages import detect_language

PARSED = {"python", "typescript", "javascript", "go"}
SKIP_SUBJECT = re.compile(r"\b(merge|revert|bump|lint|format|prettier|typo|wip)\b", re.I)
TOOLS = "Read,Edit,Write,Glob,Grep"
CONDITIONS = ("baseline", "bitroot", "forced", "hook", "hook_only")
DEFAULT_CONDITIONS = ("baseline", "bitroot")
_ABOUT = (
    "A Bitroot MCP server is connected. It holds a local index of this repository: "
    "search, task briefings (retrieve_context), relationships, change impact and git "
    "history."
)
HINTS = {
    "bitroot": _ABOUT + " Use it when it helps.",
    # Measures what the briefing adds when it is used, not whether agents choose it.
    "forced": _ABOUT
    + " Before reading or searching any file, call mcp__bitroot__retrieve_context with "
    "the task in your own words, and use the briefing to decide where to look. Use the "
    "other Bitroot tools when they help.",
}
# The hook condition also has the MCP server, with the bitroot hint; what differs is
# that `bitroot hook` briefs the agent before its first turn (ADR 0030).
HINTS["hook"] = HINTS["bitroot"]


def hook_settings(bitroot: str, home: Path) -> str:
    """Claude Code --settings JSON that runs `bitroot hook` on each prompt."""
    import shlex

    command = f"BITROOT_HOME={shlex.quote(str(home))} {shlex.quote(bitroot)} hook"
    hook = {"type": "command", "command": command, "timeout": 30}
    return json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [hook]}]}})


def bitroot_exe() -> str:
    return shutil.which("bitroot") or str(Path(sys.executable).parent / "bitroot")


PROMPT = """You are working in this repository. Complete this task by editing the code:

{task}

Do not ask questions. Make the changes you judge necessary, then reply with a short \
summary of what you changed."""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout


# -- select ---------------------------------------------------------------------------


def select(repo: Path, n: int, work: Path, seed: int, min_files: int = 1) -> None:
    name = repo.name
    clone = work / "src" / name
    if not clone.exists():
        clone.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--no-local", str(repo), str(clone)], check=True)
    log = git(clone, "log", "--no-merges", "--format=%x00%H%x1f%P%x1f%s%x1f%b%x1e", "--name-only")
    candidates = []
    for chunk in log.split("\x00")[1:]:
        head, _, files = chunk.partition("\x1e")
        sha, parents, subject, body = head.split("\x1f")
        paths = [p for p in files.split("\n") if p.strip()]
        code = [p for p in paths if detect_language(p) in PARSED]
        if (
            len(parents.split()) == 1
            and min_files <= len(code) <= 8
            and len(re.findall(r"[A-Za-z]{3,}", subject)) >= 4
            and not SKIP_SUBJECT.search(subject)
        ):
            candidates.append(
                {
                    "id": f"{name}-{sha[:8]}",
                    "repo": name,
                    "sha": sha,
                    "parent": parents.split()[0],
                    "task": (subject + ("\n\n" + body.strip() if body.strip() else ""))[:2000],
                    "changed": code,
                }
            )
    chosen = random.Random(seed).sample(candidates, min(n, len(candidates)))
    tasks_file = work / "tasks.jsonl"
    existing = (
        {json.loads(line)["id"] for line in tasks_file.open()} if tasks_file.exists() else set()
    )
    with tasks_file.open("a") as out:
        for task in chosen:
            if task["id"] not in existing:
                out.write(json.dumps(task) + "\n")
    print(f"{name}: {len(candidates)} eligible commits, {len(chosen)} selected")


# -- run ------------------------------------------------------------------------------


def prepare(work: Path, task: dict, condition: str) -> tuple[Path, Path | None]:
    clone = work / "src" / task["repo"]
    tree = work / "runs" / f"{task['id']}-{condition}"
    if tree.exists():
        subprocess.run(["git", "-C", str(clone), "worktree", "remove", "--force", str(tree)])
        shutil.rmtree(tree, ignore_errors=True)
    tree.parent.mkdir(parents=True, exist_ok=True)
    git(clone, "worktree", "add", "-q", "--detach", str(tree), task["parent"])
    if condition == "baseline":
        return tree, None
    home = work / "homes" / f"{task['id']}"
    shutil.rmtree(home, ignore_errors=True)
    env = {**os.environ, "BITROOT_HOME": str(home)}
    bitroot = shutil.which("bitroot") or str(Path(sys.executable).parent / "bitroot")
    for args in (["init", str(tree)], ["index", str(tree)]):
        done = subprocess.run([bitroot, *args], env=env, capture_output=True, text=True)
        if done.returncode:  # keep what went wrong (TECHNICAL_DEBT R2)
            failed = f"bitroot {' '.join(args)} exit {done.returncode}"
            print(f"{failed}\n{done.stderr}", file=sys.stderr)
            done.check_returncode()
    if condition == "hook_only":  # the briefing alone: no MCP server, no tool definitions
        return tree, None
    config = work / "homes" / f"{task['id']}.mcp.json"
    config.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "bitroot": {
                        "command": bitroot,
                        "args": ["mcp", "-p", str(tree)],
                        "env": {"BITROOT_HOME": str(home)},
                    }
                }
            }
        )
    )
    return tree, config


def edited_files(tree: Path) -> list[str]:
    changed = git(tree, "diff", "--name-only").split()
    untracked = git(tree, "ls-files", "--others", "--exclude-standard").split()
    return sorted(set(changed) | set(untracked))


def run_one(work: Path, task: dict, condition: str, model: str, budget: float) -> dict:
    tree, config = prepare(work, task, condition)
    empty = work / "empty-mcp.json"
    empty.write_text('{"mcpServers":{}}')
    cmd = [
        "claude", "-p", PROMPT.format(task=task["task"]),
        "--model", model, "--output-format", "stream-json", "--verbose",
        "--tools", TOOLS, "--permission-mode", "acceptEdits",
        "--strict-mcp-config", "--mcp-config", str(config or empty),
        "--no-session-persistence", "--max-budget-usd", str(budget),
        "--setting-sources", "project",
    ]  # fmt: skip
    if config is not None:
        cmd += ["--allowedTools", "mcp__bitroot", "--append-system-prompt", HINTS[condition]]
    if condition in ("hook", "hook_only"):
        cmd += [
            "--include-hook-events",
            "--settings",
            hook_settings(bitroot_exe(), work / "homes" / task["id"]),
        ]
    transcript = work / "transcripts" / f"{task['id']}-{condition}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with transcript.open("w") as out:
        try:
            code = subprocess.run(
                cmd, cwd=tree, stdout=out, stderr=subprocess.STDOUT, timeout=1200
            ).returncode
        except subprocess.TimeoutExpired:
            code = -9  # recorded as an error; the pair is dropped from the report
    wall = time.time() - started
    edited = edited_files(tree)
    patch = work / "transcripts" / f"{task['id']}-{condition}.diff"
    patch.write_text(git(tree, "diff"))
    result = summarise(task, condition, transcript, edited, wall, code)
    cleanup(work, task, tree)
    return result


def cleanup(work: Path, task: dict, tree: Path) -> None:
    """Checkouts and indexes are large; transcripts and diffs are kept."""
    clone = work / "src" / task["repo"]
    subprocess.run(["git", "-C", str(clone), "worktree", "remove", "--force", str(tree)])
    shutil.rmtree(tree, ignore_errors=True)
    shutil.rmtree(work / "homes" / task["id"], ignore_errors=True)
    subprocess.run(["git", "-C", str(clone), "worktree", "prune"])


def summarise(
    task: dict, condition: str, transcript: Path, edited: list[str], wall: float, code: int
) -> dict:
    tools: dict[str, int] = {}
    files_read: set[str] = set()
    final: dict = {}
    for line in transcript.read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            final = event
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = block.get("name", "?")
                tools[name] = tools.get(name, 0) + 1
                path = (block.get("input") or {}).get("file_path")
                if name == "Read" and path:
                    files_read.add(path)
    usage = final.get("usage") or {}
    changed = set(task["changed"])
    hit = changed & set(edited)
    return {
        "id": task["id"],
        "repo": task["repo"],
        "condition": condition,
        "exit": code,
        "is_error": bool(final.get("is_error")) or not final or code != 0,
        "cost_usd": final.get("total_cost_usd"),
        "turns": final.get("num_turns"),
        "duration_s": round((final.get("duration_ms") or wall * 1000) / 1000, 1),
        "input_tokens": (usage.get("input_tokens") or 0)
        + (usage.get("cache_read_input_tokens") or 0)
        + (usage.get("cache_creation_input_tokens") or 0),
        "output_tokens": usage.get("output_tokens"),
        "tool_calls": sum(tools.values()),
        "tools": tools,
        "files_read": len(files_read),
        "searches": tools.get("Grep", 0) + tools.get("Glob", 0),
        "bitroot_calls": sum(v for k, v in tools.items() if k.startswith("mcp__bitroot")),
        "edited": edited,
        "changed": sorted(changed),
        "touched_a_changed_file": bool(hit),
        "recall": round(len(hit) / len(changed), 3) if changed else None,
        "precision": round(len(hit) / len(edited), 3) if edited else None,
    }


def run(
    work: Path,
    model: str,
    budget: float,
    only: str | None,
    conditions: tuple[str, ...] = DEFAULT_CONDITIONS,
) -> None:
    tasks = [json.loads(line) for line in (work / "tasks.jsonl").open()]
    results_file = work / "results.jsonl"
    done = set()
    if results_file.exists():
        done = {(r["id"], r["condition"]) for r in map(json.loads, results_file.open())}
    for i, task in enumerate(tasks):
        if only and task["id"] != only:
            continue
        order = conditions if i % 2 == 0 else conditions[::-1]  # balance time-of-run drift
        for condition in order:
            if (task["id"], condition) in done:
                continue
            print(f"{task['id']} {condition} …", flush=True)
            result = run_one(work, task, condition, model, budget)
            with results_file.open("a") as out:
                out.write(json.dumps(result) + "\n")
            print(
                f"  cost ${result['cost_usd']} turns {result['turns']} "
                f"read {result['files_read']} hit {result['touched_a_changed_file']}",
                flush=True,
            )


# -- report ---------------------------------------------------------------------------


def report(work: Path) -> None:
    rows = [json.loads(line) for line in (work / "results.jsonl").open()]
    by = {(r["id"], r["condition"]): r for r in rows}
    for cond in CONDITIONS[1:]:
        if any(c == cond for _, c in by):
            compare(by, cond)
    total = sum(r["cost_usd"] or 0 for r in rows)
    print(f"total spend ${total:.2f} over {len(rows)} runs")


def compare(by: dict, cond: str) -> None:
    """Paired comparison of one Bitroot condition against the baseline."""
    ids = sorted({i for i, _ in by if (i, "baseline") in by and (i, cond) in by})
    ok = [i for i in ids if not by[(i, "baseline")]["is_error"] and not by[(i, cond)]["is_error"]]
    print(f"== {cond} vs baseline: {len(ok)} paired tasks "
          f"({len(ids) - len(ok)} pairs dropped for errors)")  # fmt: skip
    metrics = ["cost_usd", "input_tokens", "output_tokens", "turns", "duration_s",
               "tool_calls", "files_read", "searches", "recall", "precision"]  # fmt: skip
    print(f"{'metric':16}{'baseline med':>14}{cond + ' med':>14}{cond + ' lower':>15}")
    for m in metrics:
        pairs = [
            (by[(i, "baseline")][m], by[(i, cond)][m])
            for i in ok
            if by[(i, "baseline")][m] is not None and by[(i, cond)][m] is not None
        ]
        if pairs:
            lower = sum(1 for b, t in pairs if t < b)
            print(f"{m:16}{statistics.median(b for b, _ in pairs):>14.3g}"
                  f"{statistics.median(t for _, t in pairs):>14.3g}"
                  f"{lower:>10}/{len(pairs)}")  # fmt: skip
    for c in ("baseline", cond):
        hits = sum(by[(i, c)]["touched_a_changed_file"] for i in ok)
        print(f"{c}: edited a file the real commit changed in {hits}/{len(ok)}")
    used = [by[(i, cond)]["bitroot_calls"] for i in ok]
    print(f"bitroot tool calls per run: median {statistics.median(used) if used else 0}, "
          f"runs using it {sum(1 for u in used if u)}/{len(ok)}\n")  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("repo", type=Path)
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--seed", type=int, default=7)
    s.add_argument("--work", type=Path, required=True)
    s.add_argument("--min-files", type=int, default=1, help="minimum changed code files")
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--model", default="sonnet")
    r.add_argument("--budget", type=float, default=2.0)
    r.add_argument("--only")
    r.add_argument(
        "--conditions",
        default=",".join(DEFAULT_CONDITIONS),
        help=f"comma-separated, from {', '.join(CONDITIONS)}",
    )
    p = sub.add_parser("report")
    p.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "select":
        select(args.repo.expanduser().resolve(), args.n, args.work, args.seed, args.min_files)
    elif args.cmd == "run":
        conditions = tuple(c.strip() for c in args.conditions.split(",") if c.strip())
        unknown = set(conditions) - set(CONDITIONS)
        if unknown:
            parser.error(f"unknown condition(s): {', '.join(sorted(unknown))}")
        run(args.work, args.model, args.budget, args.only, conditions)
    else:
        report(args.work)


if __name__ == "__main__":
    main()
