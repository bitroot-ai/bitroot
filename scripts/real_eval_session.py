"""Long sessions: four frozen tasks in one conversation. Plan: real_eval/SESSION_PLAN.md.

Reuses the import evaluation's tasks, rules, checks and prompt, BitRoot 0.1.0b15 as the
save evaluation sets it up, and CodeGraphTool as the head-to-head launches it.

    S/tool/bitroot/bin/python scripts/real_eval_session.py run --work S --gr G --out FILE [--pilot]
    uv run python scripts/real_eval_session.py report FILE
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

CONDITIONS = ("none", "rulesfile", "bitroot", "codegraph")
REPS = 3
SEED = 20261211
# .cg-tool is git-ignored by CodeGraphTool itself, and git refuses to name an ignored path
SETUP_FILES = (":!CLAUDE.md", ":!.gitignore", ":!.mcp.json")


def sessions(tasks: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for repo in ("plane", "bitroot"):
        mine = [t for t in tasks if t["repo"] == repo]
        out[f"{repo}-a"], out[f"{repo}-b"] = mine[:4], mine[4:8]
    return out


def order(session: str, rep: int) -> list[str]:
    cells = list(CONDITIONS)
    random.Random(f"{SEED}-{session}-{rep}").shuffle(cells)
    return cells


def step_score(imp: Any, task: dict[str, Any], tree: Path, n: int) -> tuple[dict[str, Any], str]:
    """Score this prompt's own changes, then commit them so the next prompt starts clean."""
    git = imp.pilot.git
    git(tree, "add", "-A", "--", ".", *SETUP_FILES)
    diff_text = git(tree, "diff", "--cached", "--no-color", "-U0", "HEAD")
    diff = imp.parse_diff(diff_text, tree)
    verdicts = {rule: list(imp.CHECKS[rule](diff)) for rule in task["checks"]}
    git(tree, "-c", "user.name=eval", "-c", "user.email=eval@local", "commit", "-q",
        "--allow-empty", "--no-verify", "-m", f"prompt {n}")  # fmt: skip
    return verdicts, diff_text


def agent_cmd(imp: Any, tree: Path, prompt: str, condition: str, link: dict[str, Any] | None,
              config: Path, session_id: str, first: bool) -> list[str]:  # fmt: skip
    settings: dict[str, Any] = {}
    servers: dict[str, Any] = {}
    if link is not None:
        hook = {"type": "command", "command": link["hook"], "timeout": 30}
        settings["hooks"] = {"UserPromptSubmit": [{"hooks": [hook]}]}
        servers["bitroot"] = link["server"]
        settings["claudeMdExcludes"] = [str(tree / "CLAUDE.md"), str(tree.resolve() / "CLAUDE.md")]
    config.write_text(json.dumps({"mcpServers": servers}))
    cmd = [
        "claude", "-p", prompt, "--model", imp.pilot.CLAUDE_MODEL,
        "--output-format", "stream-json", "--verbose", "--tools", imp.pilot.CLAUDE_TOOLS,
        "--permission-mode", "acceptEdits", "--strict-mcp-config", "--mcp-config", str(config),
        "--max-budget-usd", "2", "--setting-sources", "project",
        "--settings", json.dumps(settings),
        *(["--session-id", session_id] if first else ["--resume", session_id]),
    ]  # fmt: skip
    if link is not None:
        cmd += ["--allowedTools", "mcp__bitroot", "--include-hook-events"]
    return cmd


def codegraph_cmd(gr: Path, prompt: str, session_id: str, first: bool) -> list[str]:
    import real_eval_codegraph as grm

    args = [a for a in grm.claude_args() if a != "--no-session-persistence"]
    args += ["--session-id", session_id] if first else ["--resume", session_id]
    return ["bash", str(gr / "home" / ".cg-tool" / "cgt"), ".", prompt, "--", *args]


def one_session(work: Path, gr: Path, exe: str, out: Path, name: str,
                tasks: list[dict[str, Any]], condition: str, rep: int,
                rules: Any) -> bool:  # fmt: skip
    import real_eval_codegraph as grm
    import real_eval_save as save

    imp = save.imp
    repo = tasks[0]["repo"]
    tag = f"{name}-{condition}-r{rep}"
    root = gr if condition == "codegraph" else work
    tree, logs = root / "trees" / f"session-{tag}", root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(tree, ignore_errors=True)
    imp.pilot.clone(repo, tree)
    repo_rules = rules["large"][repo]
    if condition != "none":
        imp.write_rules_file(tree, repo_rules)
    link = (
        imp.setup_bitroot(exe, tree, work / "home", work / "fake-home")
        if condition == "bitroot"
        else None
    )
    env = os.environ.copy()
    if condition == "codegraph":
        env |= {"PATH": f"{gr / 'bin'}:{env['PATH']}", "HOME": str(gr / "home"),
                "CLAUDE_CONFIG_DIR": str(gr / "claude-config"),
                "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}  # fmt: skip
    session_id = str(uuid.uuid4())
    for n, task in enumerate(tasks, 1):
        prompt = imp.pilot.PROMPT.format(task=task["task"])
        log = logs / f"session-{tag}-p{n}.jsonl"
        if condition == "codegraph":
            cmd = codegraph_cmd(gr, prompt, session_id, n == 1)
        else:
            cmd = agent_cmd(imp, tree, prompt, condition, link, log.with_suffix(".mcp.json"),
                            session_id, n == 1)  # fmt: skip
        started = time.time()
        with log.open("w") as f:
            try:
                code = subprocess.run(cmd, cwd=tree, env=env, stdout=f,
                                      stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      timeout=grm.TIMEOUT).returncode  # fmt: skip
            except subprocess.TimeoutExpired:
                code = -9
        wall = round(time.time() - started)
        limit = imp.full.limit_text(log)
        verdicts, patch = step_score(imp, task, tree, n)
        (logs / f"session-{tag}-p{n}.diff").write_text(patch)
        tests = None
        if n == len(tasks) and repo == "bitroot":
            tests = imp.run_tests(tree, logs / f"session-{tag}.tests.txt")
        got = grm.facts(log)
        row = {
            "session": name, "condition": condition, "rep": rep, "prompt": n,
            "task": task["id"], "repo": repo, "session_id": session_id, "exit": code,
            "limit_hit": limit, "rules": verdicts,
            "broken": sum(v[0] == "broken" for v in verdicts.values()),
            "followed": sum(v[0] == "followed" for v in verdicts.values()),
            "files_changed": len(imp.parse_diff(patch)), "wall_s": wall,
            "setup_s": round(wall - (got.get("agent_ms") or 0) / 1000), "tests": tests,
            "bitroot": imp.BITROOT_VERSION if link else None,
            "codegraph": grm.CODEGRAPH_VERSION if condition == "codegraph" else None,
            **got, "commit": imp.pilot.SOURCES[repo][1],
            "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }  # fmt: skip
        with out.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
        print(f"{tag}-p{n:<3} exit {code:>3} {wall:>4}s in {got.get('input_tokens')} {marks}",
              flush=True)  # fmt: skip
        if limit:
            return False
    shutil.rmtree(tree, ignore_errors=True)
    return True


def run(work: Path, gr: Path, out: Path, pilot: bool) -> None:
    import real_eval_codegraph as grm
    import real_eval_save as save

    imp = save.imp
    grm.check_install(gr)
    imp.full.pin_claude(work)
    exe = imp.install_bitroot(work)
    rules = imp.load_rules()
    chains = sessions(imp.tasks())
    done: set[tuple[str, str, int]] = set()
    if out.exists():
        rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
        complete: dict[tuple[str, str, int], set[int]] = {}
        for r in rows:
            if not r.get("limit_hit"):
                complete.setdefault((r["session"], r["condition"], r["rep"]), set()).add(
                    r["prompt"]
                )
        done = {k for k, v in complete.items() if v >= {1, 2, 3, 4}}
        # a session cut short is run again from prompt 1: drop its partial rows
        keep = [r for r in rows if (r["session"], r["condition"], r["rep"]) in done]
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    names = ["plane-a"] if pilot else list(chains)
    for rep in range(1, (1 if pilot else REPS) + 1):
        for name in names:
            for condition in order(name, rep):
                if (name, condition, rep) in done:
                    continue
                if not one_session(work, gr, exe, out, name, chains[name], condition, rep, rules):
                    raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("limit_hit")]
    totals: dict[tuple[str, str, int], dict[str, float]] = {}
    for r in rows:
        t = totals.setdefault((r["session"], r["condition"], r["rep"]),
                              {"input": 0, "cost": 0, "broken": 0, "prompts": 0})  # fmt: skip
        t["input"] += r.get("input_tokens") or 0
        t["cost"] += r.get("cost_usd") or 0
        t["broken"] += bool(r["broken"])
        t["prompts"] += 1
    full = {k: v for k, v in totals.items() if v["prompts"] == 4}
    for c in CONDITIONS:
        mine = [v for (s, cond, rep), v in full.items() if cond == c]
        if not mine:
            continue
        per_prompt = [statistics.median(r.get("input_tokens") or 0 for r in rows
                      if r["condition"] == c and r["prompt"] == n)
                      for n in (1, 2, 3, 4)]  # fmt: skip
        med = statistics.median(v["input"] for v in mine)
        print(f"{c:10} sessions {len(mine):2}  input/session med {med:>9,.0f}"
              f"  prompts broken {sum(v['broken'] for v in mine):3.0f}/{4 * len(mine)}"
              f"  cost ${sum(v['cost'] for v in mine):6.2f}"
              f"  per prompt {' '.join(f'{x / 1000:.0f}k' for x in per_prompt)}")  # fmt: skip
    for a, b in (("codegraph", "rulesfile"), ("bitroot", "codegraph"), ("bitroot", "rulesfile"),
                 ("codegraph", "none"), ("bitroot", "none")):  # fmt: skip
        ratios = [v["input"] / full[(s, b, rep)]["input"] for (s, c, rep), v in full.items()
                  if c == a and (s, b, rep) in full and full[(s, b, rep)]["input"]]  # fmt: skip
        if ratios:
            print(
                f"{a}/{b}: median session ratio {statistics.median(ratios):.3f} over {len(ratios)}"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--gr", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--pilot", action="store_true")
    p = sub.add_parser("report")
    p.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.work, args.gr, args.out, args.pilot)
    else:
        report(args.path)


if __name__ == "__main__":
    main()
