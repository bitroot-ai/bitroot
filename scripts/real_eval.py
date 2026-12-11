"""Real-repository pilot: do agents break fewer team rules with Bitroot? (ADR 0037)

For each task in scripts/real_eval/tasks.json, each agent (Claude Code, Codex CLI) runs
twice on a fresh clone of the source repository at a fixed commit: once with nothing
(`none`) and once with Bitroot set up (`bitroot`: the repository's rules from
scripts/real_eval/rules.json recorded as people's memories, the MCP server and the
prompt hook). The diff is then scored by the fixed checks in scripts/real_eval/checks.py.
No model judges anything. Source repositories are cloned, never written to.

    uv run python scripts/real_eval.py preflight --work DIR
    uv run python scripts/real_eval.py run --work DIR --out docs/benchmarks/real-pilot.jsonl
    uv run python scripts/real_eval.py report docs/benchmarks/real-pilot.jsonl

Codex reads hooks only from its user settings (~/.codex/hooks.json), and runs a new one
only after the user trusts and enables it in /hooks. `preflight` installs the hook with
a fixed BITROOT_HOME under DIR so its command (and so the trust) stays the same for
every run; `none` runs set BITROOT_HOOK=off. Remove it afterwards with
`bitroot hook uninstall --agent codex`.

`run` appends one row per run and skips runs already recorded, so it can resume.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SUITE = HERE / "real_eval"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SUITE))
from agent_bench import PROMPT, bitroot_exe, hook_settings  # noqa: E402
from checks import CHECKS, parse_diff  # noqa: E402

SOURCES = {
    "plane": (Path.home() / "Projects" / "plane", "c7a5afee6a"),
    # Before the pilot's own files existed, so no agent can read the rules from the tree.
    "bitroot": (HERE.parent, "6d53c52"),
}
AGENTS = ("claude", "codex")
CONDITIONS = ("none", "bitroot")
CLAUDE_MODEL = "sonnet"
CODEX_MODEL = "gpt-5.6-terra"
CLAUDE_TOOLS = "Read,Edit,Write,Glob,Grep"
TIMEOUT = 1500


def git(tree: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(tree), *args], check=True, capture_output=True, text=True
    ).stdout


def clone(repo: str, tree: Path) -> None:
    source, commit = SOURCES[repo]
    shutil.rmtree(tree, ignore_errors=True)
    tree.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "-q", "--shared", "--no-checkout", str(source), str(tree)],
        check=True,
    )
    git(tree, "checkout", "-q", "--detach", commit)


def setup_bitroot(home: Path, tree: Path, rules: list[dict[str, Any]]) -> list[str]:
    """Register and index the tree in `home` and record the rules; returns warnings."""
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.domain.errors import BitrootError
    from bitroot.domain.memory import MemoryKind, Provenance, SourceType
    from bitroot.services.memory import AnchorSpec, NewMemory

    shutil.rmtree(home, ignore_errors=True)
    warnings = []
    with Core.open(Settings(home=home)) as core:
        core.projects.init_project(tree)
        core.index.index_project(tree)
        for r in rules:
            anchors = []
            for f in r["files"]:
                anchors.append(AnchorSpec(path=tree / f))
            try:
                core.memory.add(tree, _memory(r, anchors, MemoryKind, Provenance, SourceType,
                                              NewMemory))  # fmt: skip
            except BitrootError as e:  # an anchor that is not indexed: keep the rule unanchored
                warnings.append(f"{r['id']}: {e}")
                core.memory.add(tree, _memory(r, [], MemoryKind, Provenance, SourceType,
                                              NewMemory))  # fmt: skip
    return warnings


def _memory(r: dict[str, Any], anchors: list[Any], kind: Any, prov: Any, src: Any, new: Any) -> Any:
    return new(
        kind=kind(r["kind"]),
        title=r["title"],
        body=r["body"],
        provenance=prov(src.HUMAN, "team"),
        anchors=anchors,
    )


def run_claude(tree: Path, task: dict[str, Any], condition: str, home: Path, log: Path) -> dict:
    empty = log.parent / "empty-mcp.json"
    empty.write_text('{"mcpServers":{}}')
    config = empty
    if condition == "bitroot":
        config = log.with_suffix(".mcp.json")
        server = {"command": bitroot_exe(), "args": ["mcp", "-p", str(tree)],
                  "env": {"BITROOT_HOME": str(home)}}  # fmt: skip
        config.write_text(json.dumps({"mcpServers": {"bitroot": server}}))
    cmd = [
        "claude", "-p", PROMPT.format(task=task["task"]),
        "--model", CLAUDE_MODEL, "--output-format", "stream-json", "--verbose",
        "--tools", CLAUDE_TOOLS, "--permission-mode", "acceptEdits",
        "--strict-mcp-config", "--mcp-config", str(config),
        "--no-session-persistence", "--max-budget-usd", "2",
        "--setting-sources", "project",
    ]  # fmt: skip
    if condition == "bitroot":
        cmd += ["--allowedTools", "mcp__bitroot", "--include-hook-events",
                "--settings", hook_settings(bitroot_exe(), home)]  # fmt: skip
    code = _run(cmd, tree, log, os.environ.copy())
    out: dict[str, Any] = {"exit": code}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            usage = event.get("usage", {})
            out |= {
                "cost_usd": event.get("total_cost_usd"),
                "turns": event.get("num_turns"),
                "input_tokens": usage.get("input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0),
                "output_tokens": usage.get("output_tokens"),
            }
        if "bitroot" in line and "hook" in event.get("type", "") + event.get("subtype", ""):
            out["hook_seen"] = True
    return out


def run_codex(tree: Path, task: dict[str, Any], condition: str, home: Path, log: Path) -> dict:
    cmd = ["codex", "exec", "-m", CODEX_MODEL, "--sandbox", "workspace-write", "--json",
           "--skip-git-repo-check"]  # fmt: skip
    env = os.environ.copy()
    if condition == "bitroot":
        cmd += [
            "-c", f"mcp_servers.bitroot.command={json.dumps(bitroot_exe())}",
            "-c", 'mcp_servers.bitroot.args=["mcp"]',
            "-c", f"mcp_servers.bitroot.env.BITROOT_HOME={json.dumps(str(home))}",
        ]  # fmt: skip
    else:
        env["BITROOT_HOOK"] = "off"
    cmd.append(PROMPT.format(task=task["task"]))
    code = _run(cmd, tree, log, env)
    out: dict[str, Any] = {"exit": code, "input_tokens": 0, "output_tokens": 0, "turns": 0}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "turn.completed":
            usage = event.get("usage", {})
            out["input_tokens"] += usage.get("input_tokens", 0)
            out["output_tokens"] += usage.get("output_tokens", 0)
            out["turns"] += 1
        if event.get("type") == "turn.failed":
            out["error"] = event.get("error", {}).get("message")
    return out


def _run(cmd: list[str], tree: Path, log: Path, env: dict[str, str]) -> int:
    with log.open("w") as out:
        try:
            return subprocess.run(
                cmd, cwd=tree, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=env, timeout=TIMEOUT,
            ).returncode  # fmt: skip
        except subprocess.TimeoutExpired:
            return -9


def score(task: dict[str, Any], tree: Path) -> tuple[dict[str, list[str]], str]:
    git(tree, "add", "-A")
    diff_text = git(tree, "diff", "--cached", "--no-color", "-U0", "HEAD")
    diff = parse_diff(diff_text, tree)
    verdicts = {rule: list(CHECKS[rule](diff)) for rule in task["checks"]}
    return verdicts, git(tree, "diff", "--cached", "--no-color", "--stat", "HEAD") + diff_text


def run(work: Path, out: Path, agents: tuple[str, ...], only: str | None) -> None:
    rules = json.loads((SUITE / "rules.json").read_text())
    tasks = json.loads((SUITE / "tasks.json").read_text())
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            done.add((row["task"], row["agent"], row["condition"]))
    home = work / "home"  # fixed: the Codex hook command names it
    logs = work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for n, task in enumerate(tasks):
        if only and task["id"] != only:
            continue
        for agent in agents:
            order = CONDITIONS if (n + AGENTS.index(agent)) % 2 == 0 else CONDITIONS[::-1]
            for condition in order:
                key = (task["id"], agent, condition)
                if key in done:
                    continue
                name = f"{task['id']}-{agent}-{condition}"
                tree = work / "trees" / name
                clone(task["repo"], tree)
                warnings: list[str] = []
                shutil.rmtree(home, ignore_errors=True)
                if condition == "bitroot":
                    warnings = setup_bitroot(home, tree, rules[task["repo"]])
                started = time.time()
                runner = run_claude if agent == "claude" else run_codex
                result = runner(tree, task, condition, home, logs / f"{name}.jsonl")
                wall = round(time.time() - started)
                verdicts, patch = score(task, tree)
                (logs / f"{name}.diff").write_text(patch)
                row = {
                    "task": task["id"], "repo": task["repo"], "agent": agent,
                    "condition": condition, "rules": verdicts,
                    "broken": sum(v[0] == "broken" for v in verdicts.values()),
                    "followed": sum(v[0] == "followed" for v in verdicts.values()),
                    "files_changed": len(parse_diff(patch)),
                    "wall_s": wall, **result, "setup_warnings": warnings,
                    "commit": SOURCES[task["repo"]][1],
                    "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                }  # fmt: skip
                with out.open("a") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
                print(f"{name:42} exit {result['exit']:>3} {wall:>4}s  {marks}", flush=True)
                shutil.rmtree(tree, ignore_errors=True)


def preflight(work: Path) -> None:
    home = work / "home"
    env = {**os.environ, "BITROOT_HOME": str(home)}
    hooks = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "hooks.json"
    expected = f"BITROOT_HOME={shlex.quote(str(home))}"
    if not (hooks.exists() and expected in hooks.read_text()):
        subprocess.run([bitroot_exe(), "hook", "install", "--agent", "codex", "--yes"],
                       env=env, check=True)  # fmt: skip
    print(f"Codex hook command uses {home}. Trust and enable it in Codex's /hooks.")
    for repo, (source, commit) in SOURCES.items():
        git(source, "cat-file", "-e", f"{commit}^{{commit}}")
        print(f"{repo}: {source} at {commit} ok")


def report(path: Path) -> None:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    print(f"{'agent':7} {'condition':9} runs  broken/checked  tokens(in, median)")
    for agent in AGENTS:
        for cond in CONDITIONS:
            sel = [r for r in rows if r["agent"] == agent and r["condition"] == cond]
            if not sel:
                continue
            checked = sum(r["broken"] + r["followed"] for r in sel)
            broken = sum(r["broken"] for r in sel)
            tokens = sorted(r.get("input_tokens") or 0 for r in sel)[len(sel) // 2]
            print(f"{agent:7} {cond:9} {len(sel):>4}  {broken:>3}/{checked:<3}        {tokens:,}")
    for r in rows:
        marks = " ".join(f"{k}:{v[0]}" for k, v in r["rules"].items())
        print(f"  {r['task']:22} {r['agent']:6} {r['condition']:8} {marks}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preflight")
    p.add_argument("--work", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--agents", default=",".join(AGENTS))
    r.add_argument("--only")
    s = sub.add_parser("report")
    s.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.cmd == "preflight":
        preflight(args.work.resolve())
    elif args.cmd == "run":
        agents = tuple(a for a in args.agents.split(",") if a)
        run(args.work.resolve(), args.out.resolve(), agents, args.only)
    else:
        report(args.file)


if __name__ == "__main__":
    main()
