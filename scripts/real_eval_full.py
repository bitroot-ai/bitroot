"""Full real-repository evaluation: Bitroot vs. the same rules in a rules file.

Plan and pre-registration: scripts/real_eval/FULL_PLAN.md. Reuses the pilot's runner
pieces (scripts/real_eval.py, frozen with the pilot) and adds:

- a `rulesfile` condition: the rules written as a "Team rules" section in CLAUDE.md
  (Claude Code) or appended to AGENTS.md (Codex), committed in the fresh clone so the
  scored diff does not include it;
- two arms: `small` (the 10 real rules per repository)
  and `large` (those plus the generated rules in scripts/real_eval/rules_extra.json);
  the 10 real rules come from rules_full.json (the pilot's, with P2 restated per layer);
- repetitions, run repetition by repetition so a partial run stays balanced;
- per run: the agent's model id and version (from its transcript), tool calls, the
  briefing it received and why each checked rule was or was not in it
  (real_eval/diagnose.py), and for BitRoot the test suite's result in the clone;
- a label per output file: `exploratory` (the feasibility pilot, `--tasks` a subset)
  or `confirmatory` (the frozen 240 runs). They go to different files.

Cells per task and repetition: small/none, small/rulesfile, small/bitroot,
large/rulesfile, large/bitroot. Their order is shuffled per task and repetition from a
fixed seed. `run` appends one row per run and skips rows already recorded, so it
resumes after a usage limit or an interruption. Scoring: checks_full.py, no model.

    uv run python scripts/real_eval_full.py run --work DIR --out docs/benchmarks/real-full.jsonl
    uv run python scripts/real_eval_full.py report docs/benchmarks/real-full.jsonl
    uv run python scripts/real_eval_full.py coverage --work DIR   # before any run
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
from math import comb
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval as pilot
from checks_full import CHECKS, parse_diff
from diagnose import diagnose, received_titles

SUITE = pilot.SUITE
AGENTS = ("claude", "codex")
CELLS = (
    ("small", "none"),
    ("small", "rulesfile"),
    ("small", "bitroot"),
    ("large", "rulesfile"),
    ("large", "bitroot"),
)
REPS = 3
SEED = 20261205
RULES_FILE = {"claude": "CLAUDE.md", "codex": "AGENTS.md"}
LABELS = ("exploratory", "confirmatory")
PILOT_TASKS = ("plane-stale-issues", "plane-unestimated-banner", "br-memory-cap",
               "br-update-check")  # fmt: skip
TEST_TIMEOUT = 600
# Claude Code pinned for the whole evaluation (FULL_PLAN.md): the runner calls this
# build by its versioned path, with the auto-updater off, and stops if it differs.
CLAUDE_VERSION = "2.1.323"
CLAUDE_BUILD = Path.home() / ".local" / "share" / "claude" / "versions" / CLAUDE_VERSION


def pin_claude(work: Path) -> None:
    """Put the pinned Claude Code first on PATH for this process and its children."""
    if not CLAUDE_BUILD.exists():
        raise SystemExit(f"pinned Claude Code {CLAUDE_VERSION} not found at {CLAUDE_BUILD}")
    bin_dir = work / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / "claude"
    link.unlink(missing_ok=True)
    link.symlink_to(CLAUDE_BUILD)
    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    os.environ["DISABLE_AUTOUPDATER"] = "1"
    got = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout
    if not got.startswith(CLAUDE_VERSION + " "):
        raise SystemExit(f"Claude Code is {got.strip()!r}, not the pinned {CLAUDE_VERSION}")


GIT_ID = ["-c", "user.name=eval", "-c", "user.email=eval@localhost"]


def load_rules() -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Rules per arm and repository."""
    small = json.loads((SUITE / "rules_full.json").read_text())
    small.pop("_note", None)
    small.pop("_severity", None)
    extra = json.loads((SUITE / "rules_extra.json").read_text())
    return {
        "small": small,
        "large": {repo: small[repo] + extra.get(repo, []) for repo in small},
    }


def rules_text(rules: list[dict[str, Any]]) -> str:
    """The rules as a section of CLAUDE.md / AGENTS.md: title and body of each."""
    lines = ["# Team rules", "", "Follow these rules when you change this repository.", ""]
    for r in rules:
        lines.append(f"- **{r['title']}.** {r['body']}")
    return "\n".join(lines) + "\n"


def write_rules_file(tree: Path, agent: str, rules: list[dict[str, Any]]) -> int:
    """Add the rules to the agent's rules file and commit it; returns its size in bytes."""
    path = tree / RULES_FILE[agent]
    before = path.read_text() if path.exists() else ""
    text = (before.rstrip() + "\n\n" if before else "") + rules_text(rules)
    path.write_text(text)
    pilot.git(tree, "add", "-f", RULES_FILE[agent])  # plane's .gitignore lists CLAUDE.md
    pilot.git(tree, *GIT_ID, "commit", "-q", "-m", "team rules")
    return len(text.encode())


def cell_order(task_id: str, rep: int) -> list[tuple[str, str]]:
    cells = list(CELLS)
    random.Random(f"{SEED}-{task_id}-{rep}").shuffle(cells)
    return cells


def score(task: dict[str, Any], tree: Path) -> tuple[dict[str, list[str]], str]:
    pilot.git(tree, "add", "-A")
    diff_text = pilot.git(tree, "diff", "--cached", "--no-color", "-U0", "HEAD")
    diff = parse_diff(diff_text, tree)
    verdicts = {rule: list(CHECKS[rule](diff)) for rule in task["checks"]}
    stat = pilot.git(tree, "diff", "--cached", "--no-color", "--stat", "HEAD")
    return verdicts, stat + diff_text


def run(
    work: Path, out: Path, agents: tuple[str, ...], reps: int, only: set[str] | None,
    label: str,
) -> None:  # fmt: skip
    if "claude" in agents:
        pin_claude(work)
    rules = load_rules()
    tasks = json.loads((SUITE / "tasks_full.json").read_text())
    home = work / "home"
    logs = work / "logs"
    done = set()
    attempts: dict[tuple[str, str, str, str, int], int] = {}
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            if row.get("label") != label:
                raise SystemExit(f"{out} holds {row.get('label')} runs; use another file")
            key = (row["task"], row["agent"], row["arm"], row["condition"], row["rep"])
            attempts[key] = attempts.get(key, 0) + 1
            if not stopped_by_limit(row, logs):
                done.add(key)
    logs.mkdir(parents=True, exist_ok=True)
    for rep in range(1, reps + 1):
        for task in tasks:
            if only and task["id"] not in only:
                continue
            for agent in agents:
                for arm, condition in cell_order(task["id"], rep):
                    key = (task["id"], agent, arm, condition, rep)
                    if key in done:
                        continue
                    if arm == "small" or condition != "none":
                        row = _one(work, out, home, logs, task, agent, arm, condition, rep,
                                   rules, label, attempts.get(key, 0) + 1)  # fmt: skip
                        if row["limit_hit"]:
                            raise SystemExit(
                                "stopped: the agent's usage limit was hit; "
                                "run again after it resets to retry this run"
                            )


def _one(
    work: Path, out: Path, home: Path, logs: Path, task: dict[str, Any], agent: str,
    arm: str, condition: str, rep: int, rules: dict[str, dict[str, list[dict[str, Any]]]],
    label: str, attempt: int = 1,
) -> dict[str, Any]:  # fmt: skip
    name = f"{task['id']}-{agent}-{arm}-{condition}-r{rep}"
    if attempt > 1:
        name += f"-a{attempt}"  # earlier attempts' logs and diffs are kept
    tree = work / "trees" / name
    pilot.clone(task["repo"], tree)
    repo_rules = rules[arm][task["repo"]]
    warnings: list[str] = []
    rules_bytes = 0
    shutil.rmtree(home, ignore_errors=True)
    retrieval: dict[str, Any] = {}
    checked = {r["id"]: r["title"] for r in repo_rules if r["id"] in task["checks"]}
    if condition == "bitroot":
        warnings = pilot.setup_bitroot(home, tree, repo_rules)
        unanchored = {w.split(":", 1)[0] for w in warnings}
        retrieval = diagnose(home, tree, pilot.PROMPT.format(task=task["task"]), checked,
                             unanchored)  # fmt: skip
    elif condition == "rulesfile":
        rules_bytes = write_rules_file(tree, agent, repo_rules)
    started = time.time()
    runner = pilot.run_claude if agent == "claude" else pilot.run_codex
    # The pilot's runners know "bitroot" (MCP server + hook) and anything else as none.
    result = runner(tree, task, "bitroot" if condition == "bitroot" else "none", home,
                    logs / f"{name}.jsonl")  # fmt: skip
    wall = round(time.time() - started)
    log = logs / f"{name}.jsonl"
    verdicts, patch = score(task, tree)
    (logs / f"{name}.diff").write_text(patch)
    received, briefing_chars = received_titles(log) if condition == "bitroot" else ([], 0)
    by_title = {r["title"]: r["id"] for r in repo_rules}
    tests = run_tests(tree, logs / f"{name}.tests.txt") if task["repo"] == "bitroot" else None
    row = {
        "label": label, "attempt": attempt, "limit_hit": limit_text(log),
        "task": task["id"], "repo": task["repo"], "agent": agent, "arm": arm,
        "condition": condition, "rep": rep, "rules": verdicts, "pinned": CLAUDE_VERSION,
        "broken": sum(v[0] == "broken" for v in verdicts.values()),
        "followed": sum(v[0] == "followed" for v in verdicts.values()),
        "files_changed": len(parse_diff(patch)), "wall_s": wall, **result,
        "rules_count": len(repo_rules) if condition != "none" else 0,
        "rules_file_bytes": rules_bytes, "setup_warnings": warnings,
        "retrieval": retrieval, "received": [by_title.get(t, "?") for t in received],
        "briefing_chars": briefing_chars, "tests": tests, **transcript_facts(log, agent),
        "commit": pilot.SOURCES[task["repo"]][1], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }  # fmt: skip
    with out.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
    print(f"{name:56} exit {result['exit']:>3} {wall:>4}s  {marks}", flush=True)
    shutil.rmtree(tree, ignore_errors=True)
    return row


LIMIT_MARKERS = ("hit your", "usage limit", "rate limit")


def limit_text(log: Path) -> bool:
    """Whether the agent stopped because its plan's usage limit was hit (Claude Code
    reports it as an error result with HTTP 429; Codex as a failed turn)."""
    if not log.exists():
        return False
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        text = json.dumps(event.get("result") or event.get("error") or "").lower()
        if (event.get("api_error_status") == 429 or event.get("type") == "turn.failed") and any(
            m in text for m in LIMIT_MARKERS
        ):
            return True
    return False


def stopped_by_limit(row: dict[str, Any], logs: Path) -> bool:
    """A recorded run the usage limit stopped: retried, and not scored. Rows written
    before this field existed are judged from their transcript."""
    if "limit_hit" in row:
        return bool(row["limit_hit"])
    name = f"{row['task']}-{row['agent']}-{row['arm']}-{row['condition']}-r{row['rep']}"
    return limit_text(logs / f"{name}.jsonl")


def scored(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first complete attempt of each run (FULL_PLAN.md); limit-stopped attempts
    are kept in the file and counted in the report, not scored."""
    seen: set[tuple[Any, ...]] = set()
    out = []
    for r in rows:
        key = (r["task"], r["agent"], r["arm"], r["condition"], r["rep"])
        if r.get("limit_hit") or key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def transcript_facts(log: Path, agent: str) -> dict[str, Any]:
    """Model id, agent version and tool calls by name, from a Claude Code transcript."""
    facts: dict[str, Any] = {"model_id": None, "agent_version": None, "tool_calls": {}}
    if agent != "claude" or not log.exists():
        return facts
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("subtype") == "init":
            facts["model_id"] = event.get("model")
            facts["agent_version"] = event.get("claude_code_version")
        if event.get("type") == "assistant":
            for block in event.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    name = block.get("name", "?")
                    facts["tool_calls"][name] = facts["tool_calls"].get(name, 0) + 1
    return facts


def run_tests(tree: Path, out: Path) -> dict[str, Any]:
    """BitRoot's test suite in the clone, against the clone's source (not the installed
    package). Counts from pytest's summary line; the output is kept."""
    env = os.environ | {"PYTHONPATH": str(tree / "src")}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", "tests"]
    try:
        done = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True,
                              timeout=TEST_TIMEOUT, stdin=subprocess.DEVNULL)  # fmt: skip
        text, code = done.stdout + done.stderr, done.returncode
    except subprocess.TimeoutExpired:
        text, code = "timed out", -9
    out.write_text(text)
    counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?)", text)}
    failed = re.findall(r"^FAILED (\S+)", text, re.M)
    return {"exit": code, "passed": counts.get("passed", 0),
            "failed": counts.get("failed", 0) + counts.get("error", 0) + counts.get("errors", 0),
            "failing": failed[:20]}  # fmt: skip


def coverage(work: Path) -> None:
    """Before any run: for each task and arm, why each checked rule is or is not in the
    first briefing. One prepared clone and Bitroot home per arm and repository."""
    rules = load_rules()
    tasks = json.loads((SUITE / "tasks_full.json").read_text())
    totals: dict[str, dict[str, int]] = {}
    for arm in ("small", "large"):
        for repo in ("plane", "bitroot"):
            tree, home = work / f"{arm}-{repo}" / "tree", work / f"{arm}-{repo}" / "home"
            pilot.clone(repo, tree)
            warnings = pilot.setup_bitroot(home, tree, rules[arm][repo])
            unanchored = {w.split(":", 1)[0] for w in warnings}
            for task in (t for t in tasks if t["repo"] == repo):
                checked = {r["id"]: r["title"] for r in rules[arm][repo]
                           if r["id"] in task["checks"]}  # fmt: skip
                found = diagnose(home, tree, pilot.PROMPT.format(task=task["task"]), checked,
                                 unanchored)  # fmt: skip
                cells = []
                for rule in task["checks"]:
                    stage, rank = found[rule]["stage"], found[rule]["rank"]
                    totals.setdefault(arm, {}).setdefault(stage, 0)
                    totals[arm][stage] += 1
                    cells.append(f"{rule} {stage}" + (f" #{rank}" if rank and rank > 8 else ""))
                print(f"{arm:5} {task['id']:30} " + "; ".join(cells), flush=True)
    for arm, counts in totals.items():
        print(arm, ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


# -- analysis (fixed in FULL_PLAN.md before the runs) ------------------------------------


def broken_rate(rows: list[dict[str, Any]]) -> tuple[int, int]:
    broken = sum(r["broken"] for r in rows)
    return broken, broken + sum(r["followed"] for r in rows)


def paired_bootstrap(
    rows: list[dict[str, Any]], arm: str, a: str, b: str, draws: int = 10_000
) -> tuple[float, float]:
    """Broken-rate difference a - b and its one-sided 95% upper bound, resampling tasks."""
    by_task: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in rows:
        if r["arm"] == arm and r["condition"] in (a, b):
            by_task.setdefault(r["task"], {}).setdefault(r["condition"], []).append(r)
    tasks = [t for t, c in by_task.items() if a in c and b in c]
    if not tasks:
        return float("nan"), float("nan")

    def diff(sample: list[str]) -> float:
        ba, ca = broken_rate([r for t in sample for r in by_task[t][a]])
        bb, cb = broken_rate([r for t in sample for r in by_task[t][b]])
        return (ba / ca if ca else 0.0) - (bb / cb if cb else 0.0)

    rng = random.Random(SEED)
    stats = sorted(diff([rng.choice(tasks) for _ in tasks]) for _ in range(draws))
    return diff(tasks), stats[int(0.95 * draws)]


def sign_test(rows: list[dict[str, Any]], arm: str, a: str, b: str) -> tuple[int, int, float]:
    """Checks broken under a only vs. under b only, paired by task, rep and rule."""
    verdict: dict[tuple[str, int, str, str], str] = {}
    for r in rows:
        if r["arm"] == arm and r["condition"] in (a, b):
            for rule, (v, _) in r["rules"].items():
                verdict[(r["task"], r["rep"], rule, r["condition"])] = v
    only_a = only_b = 0
    for (task, rep, rule, cond), v in verdict.items():
        if cond != a:
            continue
        w = verdict.get((task, rep, rule, b))
        if w is None or "n/a" in (v, w):
            continue
        only_a += v == "broken" and w == "followed"
        only_b += w == "broken" and v == "followed"
    n = only_a + only_b
    p = sum(comb(n, k) for k in range(min(only_a, only_b) + 1)) * 2 / 2**n if n else 1.0
    return only_a, only_b, min(p, 1.0)


def report(path: Path, logs: Path | None = None) -> None:
    every = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    logs = logs or path.parent / path.stem  # transcripts, for rows from before limit_hit
    for r in every:
        r["limit_hit"] = stopped_by_limit(r, logs)
    rows = scored(every)
    print(
        f"{len(every)} attempts recorded, {len(every) - len(rows)} not scored "
        f"(stopped by the usage limit or repeated); {len(rows)} runs scored\n"
    )
    print(f"{'agent':7} {'arm':6} {'condition':10} runs  broken/checked  "
          "input tokens (median)  cost")  # fmt: skip
    for agent in AGENTS:
        for arm, cond in CELLS:
            sel = [r for r in rows if r["agent"] == agent and r["arm"] == arm
                   and r["condition"] == cond]  # fmt: skip
            if not sel:
                continue
            broken, checked = broken_rate(sel)
            tokens = statistics.median(r.get("input_tokens") or 0 for r in sel)
            cost = sum(r.get("cost_usd") or 0 for r in sel)
            print(f"{agent:7} {arm:6} {cond:10} {len(sel):>4}  {broken:>3}/{checked:<4}"
                  f"        {tokens:>12,.0f}  ${cost:.2f}")  # fmt: skip
    for agent in AGENTS:
        mine = [r for r in rows if r["agent"] == agent]
        if not mine:
            continue
        for arm in ("large", "small"):
            d, upper = paired_bootstrap(mine, arm, "bitroot", "rulesfile")
            a, b, p = sign_test(mine, arm, "bitroot", "rulesfile")
            print(f"{agent} {arm}: bitroot - rulesfile broken rate {d:+.3f} "
                  f"(one-sided 95% upper bound {upper:+.3f}; non-inferior if <= +0.050); "
                  f"broken only with bitroot {a}, only with rules file {b}, "
                  f"sign test p={p:.3f}")  # fmt: skip
            without = [r | {"rules": {k: v for k, v in r["rules"].items() if k != "P2"}}
                       for r in mine]  # fmt: skip
            for r in without:
                r["broken"] = sum(v[0] == "broken" for v in r["rules"].values())
                r["followed"] = sum(v[0] == "followed" for v in r["rules"].values())
            d, upper = paired_bootstrap(without, arm, "bitroot", "rulesfile")
            print(f"  sensitivity, without P2: {d:+.3f} (upper bound {upper:+.3f})")
    _breakdowns(rows)
    _retrieval(rows)
    _runs(rows)


def _breakdowns(rows: list[dict[str, Any]]) -> None:
    """Broken / applicable checks per cell, by repository, task category and severity."""
    tasks = {t["id"]: t for t in json.loads((SUITE / "tasks_full.json").read_text())}
    small = json.loads((SUITE / "rules_full.json").read_text())
    severity = {r["id"]: r.get("severity", "?") for repo in ("plane", "bitroot")
                for r in small[repo]}  # fmt: skip
    keys = {
        "repo": lambda r, _rule: [r["repo"]],
        "category": lambda r, _rule: tasks[r["task"]].get("categories", []),
        "severity": lambda _r, rule: [severity.get(rule, "?")],
    }
    for name, key in keys.items():
        table: dict[tuple[str, str, str, str], list[int]] = {}
        for r in rows:
            for rule, (v, _) in r["rules"].items():
                if v == "n/a":
                    continue
                for k in key(r, rule):
                    cell = table.setdefault((k, r["agent"], r["arm"], r["condition"]), [0, 0])
                    cell[0] += v == "broken"
                    cell[1] += 1
        print(f"\nbroken/applicable by {name}:")
        for (k, agent, arm, cond), (b, n) in sorted(table.items()):
            print(f"  {k:12} {agent:6} {arm:5} {cond:9} {b:>3}/{n}")


def _retrieval(rows: list[dict[str, Any]]) -> None:
    """Bitroot runs: checked rules received (recall), the share of received rules that
    were checked ones (a lower bound on precision: unchecked rules can be relevant too),
    and the stage that dropped each missed rule."""
    print("\nretrieval (bitroot runs):")
    for arm in ("small", "large"):
        sel = [r for r in rows if r["arm"] == arm and r["condition"] == "bitroot"]
        if not sel:
            continue
        checked = sum(len(r["rules"]) for r in sel)
        got = sum(len(set(r.get("received", [])) & set(r["rules"])) for r in sel)
        shown = sum(len(r.get("received", [])) for r in sel)
        stages: dict[str, int] = {}
        for r in sel:
            for rule in r["rules"]:
                stage = r.get("retrieval", {}).get(rule, {}).get("stage", "?")
                stages[stage] = stages.get(stage, 0) + 1
        print(
            f"  {arm:5} recall {got}/{checked}; checked among received {got}/{shown}; "
            + ", ".join(f"{k} {v}" for k, v in sorted(stages.items()))
        )
        chars = [r.get("briefing_chars", 0) for r in sel]
        print(f"        briefing characters median {statistics.median(chars):,.0f}")


def _runs(rows: list[dict[str, Any]]) -> None:
    """Failed runs, test results, tool calls, time, and the agent versions seen."""
    print("\nruns:")
    for arm, cond in CELLS:
        sel = [r for r in rows if r["arm"] == arm and r["condition"] == cond]
        if not sel:
            continue
        failed = sum(r.get("exit") != 0 for r in sel)
        tested = [r["tests"] for r in sel if r.get("tests")]
        green = sum(t["exit"] == 0 for t in tested)
        calls = statistics.median(sum(r.get("tool_calls", {}).values()) for r in sel)
        wall = statistics.median(r.get("wall_s", 0) for r in sel)
        print(
            f"  {arm:5} {cond:9} runs {len(sel):>3}, agent exit != 0: {failed}, "
            f"BitRoot tests green {green}/{len(tested)}, tool calls median {calls:.0f}, "
            f"wall median {wall:.0f}s"
        )
    versions = sorted({(r.get("model_id"), r.get("agent_version")) for r in rows}, key=str)
    print("  model / agent versions seen:", versions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--agents", default="claude")
    r.add_argument("--reps", type=int, default=REPS)
    r.add_argument("--tasks", help="comma-separated task ids (default: all 16)")
    r.add_argument(
        "--pilot",
        action="store_true",
        help=f"the feasibility pilot: {', '.join(PILOT_TASKS)}, 1 rep, exploratory",
    )
    r.add_argument("--label", choices=LABELS, default="confirmatory")
    c = sub.add_parser("coverage")
    c.add_argument("--work", type=Path, required=True)
    s = sub.add_parser("report")
    s.add_argument("file", type=Path)
    s.add_argument("--logs", type=Path, help="the run's transcripts (default: next to FILE)")
    args = parser.parse_args()
    if args.cmd == "run":
        agents = tuple(a for a in args.agents.split(",") if a)
        only = set(args.tasks.split(",")) if args.tasks else None
        reps, label = args.reps, args.label
        if args.pilot:
            only, reps, label = set(PILOT_TASKS), 1, "exploratory"
        if only is not None and label == "confirmatory":
            raise SystemExit("a subset of tasks is exploratory: pass --label exploratory")
        run(args.work.resolve(), args.out.resolve(), agents, reps, only, label)
    elif args.cmd == "coverage":
        coverage(args.work.resolve())
    elif args.cmd == "report":
        report(args.file, args.logs)


if __name__ == "__main__":
    main()
