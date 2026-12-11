"""Second real-repository evaluation: imported rules against a rules file.

Plan and pre-registration: scripts/real_eval/IMPORT_PLAN.md. The first evaluation's
runner (real_eval_full.py) and checks stay frozen; this runner reuses their pieces and
changes what the plan changes:

- the rules are written into CLAUDE.md, one ``##`` section each ("Applies to `path`."
  for a rule about files, "Severity: high." for a high-severity rule), in every
  condition but ``none``, and committed so they are not in the scored diff;
- Bitroot is 0.1.0b3 installed from its wheel (SHA-256 checked), set up on the clone
  with ``bitroot setup --agent claude --yes`` under a per-run HOME, so the rules are
  **imported**. The agent gets the hook command and MCP server setup wrote, passed on
  the command line (``--setting-sources project`` would not load the per-run HOME);
- conditions: ``none``, ``rulesfile`` (CLAUDE.md loaded, no Bitroot), ``bitroot``
  (CLAUDE.md imported by Bitroot but excluded from the agent's context with
  ``claudeMdExcludes``) and ``both`` (CLAUDE.md loaded and Bitroot);
- checks from checks_import.py (P3 corrected, ADR 0040 decision 5);
- per run, the first turn's input tokens, so a rules file leaking into ``bitroot``
  shows (the plan's leak test).

The first call installs 0.1.0b3 into DIR/tool and stops; every call after that runs
with the installed Bitroot's own Python, so the diagnosis ranks with the code under test:

    uv run python scripts/real_eval_import.py coverage --work DIR    # installs, then stops
    DIR/tool/bitroot/bin/python scripts/real_eval_import.py coverage --work DIR
    DIR/tool/bitroot/bin/python scripts/real_eval_import.py run --pilot --work DIR --out FILE
    DIR/tool/bitroot/bin/python scripts/real_eval_import.py run --work DIR \
        --out docs/benchmarks/real-import.jsonl
    DIR/tool/bitroot/bin/python scripts/real_eval_import.py report FILE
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
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval as pilot
import real_eval_full as full
from checks_import import CHECKS, parse_diff
from diagnose import diagnose, received_titles

SUITE = pilot.SUITE
ROOT = Path(__file__).resolve().parents[1]
CELLS = (
    ("small", "none"),
    ("small", "rulesfile"),
    ("small", "bitroot"),
    ("large", "rulesfile"),
    ("large", "bitroot"),
    ("large", "both"),
)
BITROOT_CONDITIONS = ("bitroot", "both")
REPS = 3
SEED = 20261207
LABELS = ("exploratory", "confirmatory")
PILOT_TASKS = ("plane-label-merge", "plane-module-overdue-badge", "br-memory-pin",
               "br-import-url")  # fmt: skip
RULES_FILE = "CLAUDE.md"
IMPORTED = "CLAUDE.md: "  # imported sections' titles start with their file
WHEEL = "bitroot-0.1.0b3-py3-none-any.whl"
WHEEL_PATH = "dl/e6c7c22b7e481391/" + WHEEL
WHEEL_SHA256 = "e6c7c22b7e481391d398018c23dd9addf6da707fe5c6d38bbf801e86fb4b8065"
WHEEL_URL = "https://bitroot-delta.vercel.app/" + WHEEL_PATH
BITROOT_VERSION = "0.1.0b3"


# -- rules -------------------------------------------------------------------------------


def load_rules() -> dict[str, dict[str, list[dict[str, Any]]]]:
    small = json.loads((SUITE / "rules_import.json").read_text())
    small.pop("_note", None)
    small.pop("_severity", None)
    extra = json.loads((SUITE / "rules_extra.json").read_text())
    return {
        "small": small,
        "large": {repo: small[repo] + extra.get(repo, []) for repo in small},
    }


def rules_text(rules: list[dict[str, Any]]) -> str:
    """The rules as CLAUDE.md, one section each (recall_eval.py --import named)."""
    parts = ["# Team rules\n"]
    for r in rules:
        body = [r["body"]]
        if r["files"]:
            body.append("Applies to " + ", ".join(f"`{f}`" for f in r["files"]) + ".")
        if r.get("severity") == "high":
            body.append("Severity: high.")
        parts.append(f"## {r['title']}\n\n" + " ".join(b for b in body if b) + "\n")
    return "\n".join(parts)


def write_rules_file(tree: Path, rules: list[dict[str, Any]]) -> int:
    path = tree / RULES_FILE
    if path.exists():
        raise SystemExit(f"{path} already exists at the pinned commit; the plan assumes not")
    text = rules_text(rules)
    path.write_text(text)
    pilot.git(tree, "add", "-f", RULES_FILE)  # plane's .gitignore lists CLAUDE.md
    pilot.git(tree, *full.GIT_ID, "commit", "-q", "-m", "team rules")
    return len(text.encode())


# -- Bitroot 0.1.0b3 ---------------------------------------------------------------------


def install_bitroot(work: Path) -> str:
    """Install the 0.1.0b3 wheel into ``work/tool``; returns the ``bitroot`` path."""
    wheel = ROOT / "site" / WHEEL_PATH
    if not wheel.exists():
        wheel = work / WHEEL
        if not wheel.exists():
            urllib.request.urlretrieve(WHEEL_URL, wheel)  # the fixed https URL above
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    if digest != WHEEL_SHA256:
        raise SystemExit(f"{wheel} has SHA-256 {digest}, not the frozen {WHEEL_SHA256}")
    tool, bin_dir = work / "tool", work / "tool-bin"
    env = os.environ | {"UV_TOOL_DIR": str(tool), "UV_TOOL_BIN_DIR": str(bin_dir)}
    exe = bin_dir / "bitroot"
    if not exe.exists():  # the installer's command (site/install.sh), extras included
        spec = f"bitroot[mcp,api] @ file://{wheel.resolve()}"
        subprocess.run(["uv", "tool", "install", "--force", "--reinstall", "--quiet", spec],
                       env=env, check=True, capture_output=True)  # fmt: skip
    got = subprocess.run([str(exe), "--version"], capture_output=True, text=True).stdout
    if got.strip() != f"bitroot {BITROOT_VERSION}":
        raise SystemExit(f"installed Bitroot reports {got.strip()!r}")
    _running_the_wheel(tool)
    return str(exe)


def _running_the_wheel(tool: Path) -> None:
    """The diagnosis ranks in this process, so ``bitroot`` must be the installed
    0.1.0b3, not this repository's src (which moves on). Run the runner with the
    tool's own Python."""
    import bitroot

    where = Path(bitroot.__file__).resolve()
    if bitroot.__version__ != BITROOT_VERSION or tool.resolve() not in where.parents:
        python = tool / "bitroot" / "bin" / "python"
        raise SystemExit(
            f"bitroot here is {bitroot.__version__} from {where}. Run this script with the "
            f"installed {BITROOT_VERSION}'s Python:\n  {python} {' '.join(sys.argv)}"
        )


def setup_bitroot(exe: str, tree: Path, home: Path, fake_home: Path) -> dict[str, Any]:
    """``bitroot setup`` as a user runs it, with HOME and BITROOT_HOME per run. Returns
    the hook command and MCP server it wrote, and its output."""
    shutil.rmtree(home, ignore_errors=True)
    shutil.rmtree(fake_home, ignore_errors=True)
    fake_home.mkdir(parents=True)
    env = os.environ | {"HOME": str(fake_home), "BITROOT_HOME": str(home)}
    done = subprocess.run([exe, "setup", "--agent", "claude", "--yes", "--json"], cwd=tree,
                          env=env, capture_output=True, text=True, timeout=1200)  # fmt: skip
    if done.returncode != 0:
        raise SystemExit(f"bitroot setup failed in {tree}:\n{done.stdout}{done.stderr}")
    report = json.loads(done.stdout)
    agent = report["agent"]
    connected = agent["status"] in ("connected", "updated", "already_connected")
    # 0.1.0b3's own bug (fixed after it): with BITROOT_HOME set, its `claude mcp add`
    # put the server's name after -e, which Claude Code read as an environment
    # variable. Users without BITROOT_HOME are not affected. The runner then gives the
    # agent the server that command meant to register (IMPORT_PLAN.md).
    known_bug = (
        agent["status"] == "failed" and "environment variable format: bitroot" in (agent["detail"])
    )
    hooked = report["hook"]["status"] in ("installed", "updated", "already_installed")
    if not (report["mcp_ready"] and (connected or known_bug) and hooked):
        raise SystemExit(f"bitroot setup did not connect Claude Code in {tree}:\n{done.stdout}")
    settings = json.loads((fake_home / ".claude" / "settings.json").read_text())
    hooks = settings["hooks"]["UserPromptSubmit"]
    commands = [
        h["command"] for entry in hooks for h in entry["hooks"] if "bitroot" in h["command"]
    ]
    if len(commands) != 1:
        raise SystemExit(f"expected one Bitroot hook from setup, found {commands}")
    server = server_from_command(agent["command"]) if known_bug else _registered(fake_home, tree)
    if not server:
        raise SystemExit(f"setup did not connect Claude Code's MCP server for {tree}")
    return {"hook": commands[0], "server": server, "setup": report}


def server_from_command(command: list[str]) -> dict[str, Any]:
    """The MCP server a `claude mcp add ... -e K=V ... -- EXE ARGS` command registers."""
    split = command.index("--")
    env = dict(command[i + 1].split("=", 1) for i in range(split) if command[i] in ("-e", "--env"))
    return {"type": "stdio", "command": command[split + 1], "args": command[split + 2 :],
            "env": env}  # fmt: skip


def _registered(fake_home: Path, tree: Path) -> dict[str, Any] | None:
    state = json.loads((fake_home / ".claude.json").read_text())
    projects = state.get("projects", {})
    entry = projects.get(str(tree)) or projects.get(str(tree.resolve())) or {}
    server: dict[str, Any] | None = entry.get("mcpServers", {}).get("bitroot")
    return server


def unanchored_rules(home: Path, tree: Path, rules: list[dict[str, Any]]) -> set[str]:
    """Rule ids that name files but were imported without an anchor to any of them."""
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.domain.memory import is_rules_file

    by_title = {IMPORTED + r["title"]: r for r in rules}
    out = set()
    with Core.open(Settings(home=home)) as core:
        for memory in core.memory.list_memories(tree):
            r = by_title.get(memory.title)
            if r and r["files"]:
                code = [a for a in memory.anchors if a.path and not is_rules_file(a.path)]
                if not code:
                    out.add(r["id"])
    return out


# -- one run -----------------------------------------------------------------------------


def run_claude(tree: Path, task: dict[str, Any], condition: str, link: dict[str, Any] | None,
               log: Path) -> dict[str, Any]:  # fmt: skip
    """The pilot's Claude Code command, with setup's hook and server, and CLAUDE.md
    excluded from the agent's context in ``bitroot``."""
    settings: dict[str, Any] = {}
    servers: dict[str, Any] = {}
    if link is not None:
        hook = {"type": "command", "command": link["hook"], "timeout": 30}
        settings["hooks"] = {"UserPromptSubmit": [{"hooks": [hook]}]}
        servers["bitroot"] = link["server"]
    if condition == "bitroot":
        settings["claudeMdExcludes"] = [str(tree / RULES_FILE), str(tree.resolve() / RULES_FILE)]
    config = log.with_suffix(".mcp.json")
    config.write_text(json.dumps({"mcpServers": servers}))
    cmd = [
        "claude", "-p", pilot.PROMPT.format(task=task["task"]),
        "--model", pilot.CLAUDE_MODEL, "--output-format", "stream-json", "--verbose",
        "--tools", pilot.CLAUDE_TOOLS, "--permission-mode", "acceptEdits",
        "--strict-mcp-config", "--mcp-config", str(config),
        "--no-session-persistence", "--max-budget-usd", "2",
        "--setting-sources", "project", "--settings", json.dumps(settings),
    ]  # fmt: skip
    if link is not None:
        cmd += ["--allowedTools", "mcp__bitroot", "--include-hook-events"]
    code = pilot._run(cmd, tree, log, os.environ.copy())
    out: dict[str, Any] = {"exit": code, "first_input_tokens": None}
    for line in log.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "assistant" and out["first_input_tokens"] is None:
            usage = event.get("message", {}).get("usage", {})
            out["first_input_tokens"] = sum(
                usage.get(k) or 0
                for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
            )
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
    return out


def run_tests(tree: Path, out: Path) -> dict[str, Any]:
    """The first evaluation's test run, with this repository's environment (it has
    pytest; the installed tool does not)."""
    python = ROOT / ".venv" / "bin" / "python"
    saved, sys.executable = sys.executable, str(python)
    try:
        return full.run_tests(tree, out)
    finally:
        sys.executable = saved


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


def tasks() -> list[dict[str, Any]]:
    return list(json.loads((SUITE / "tasks_import.json").read_text()))


def run(work: Path, out: Path, reps: int, only: set[str] | None, label: str) -> None:
    full.pin_claude(work)
    exe = install_bitroot(work)
    rules = load_rules()
    logs = work / "logs"
    done = set()
    attempts: dict[tuple[str, str, str, int], int] = {}
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            if row.get("label") != label:
                raise SystemExit(f"{out} holds {row.get('label')} runs; use another file")
            key = (row["task"], row["arm"], row["condition"], row["rep"])
            attempts[key] = attempts.get(key, 0) + 1
            if not row.get("limit_hit"):
                done.add(key)
    logs.mkdir(parents=True, exist_ok=True)
    for rep in range(1, reps + 1):
        for task in tasks():
            if only and task["id"] not in only:
                continue
            for arm, condition in cell_order(task["id"], rep):
                key = (task["id"], arm, condition, rep)
                if key in done:
                    continue
                row = _one(work, exe, out, logs, task, arm, condition, rep, rules, label,
                           attempts.get(key, 0) + 1)  # fmt: skip
                if row["limit_hit"]:
                    raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def _one(
    work: Path, exe: str, out: Path, logs: Path, task: dict[str, Any], arm: str,
    condition: str, rep: int, rules: dict[str, dict[str, list[dict[str, Any]]]], label: str,
    attempt: int,
) -> dict[str, Any]:  # fmt: skip
    name = f"{task['id']}-{arm}-{condition}-r{rep}" + (f"-a{attempt}" if attempt > 1 else "")
    tree = work / "trees" / name
    home, fake_home = work / "home", work / "fake-home"
    pilot.clone(task["repo"], tree)
    repo_rules = rules[arm][task["repo"]]
    rules_bytes = write_rules_file(tree, repo_rules) if condition != "none" else 0
    link = None
    retrieval: dict[str, Any] = {}
    if condition in BITROOT_CONDITIONS:
        link = setup_bitroot(exe, tree, home, fake_home)
        checked = {r["id"]: IMPORTED + r["title"] for r in repo_rules if r["id"] in task["checks"]}
        retrieval = diagnose(home, tree, pilot.PROMPT.format(task=task["task"]), checked,
                             unanchored_rules(home, tree, repo_rules))  # fmt: skip
    log = logs / f"{name}.jsonl"
    started = time.time()
    result = run_claude(tree, task, condition, link, log)
    wall = round(time.time() - started)
    verdicts, patch = score(task, tree)
    (logs / f"{name}.diff").write_text(patch)
    received, briefing_chars = received_titles(log) if link else ([], 0)
    by_title = {IMPORTED + r["title"]: r["id"] for r in repo_rules}
    tests = run_tests(tree, logs / f"{name}.tests.txt") if task["repo"] == "bitroot" else None
    row = {
        "label": label, "attempt": attempt, "limit_hit": full.limit_text(log),
        "task": task["id"], "repo": task["repo"], "agent": "claude", "arm": arm,
        "condition": condition, "rep": rep, "rules": verdicts, "pinned": full.CLAUDE_VERSION,
        "bitroot": BITROOT_VERSION if link else None,
        "broken": sum(v[0] == "broken" for v in verdicts.values()),
        "followed": sum(v[0] == "followed" for v in verdicts.values()),
        "files_changed": len(parse_diff(patch)), "wall_s": wall, **result,
        "rules_count": len(repo_rules) if condition != "none" else 0,
        "rules_file_bytes": rules_bytes, "retrieval": retrieval,
        "received": [by_title.get(t, "?") for t in received], "briefing_chars": briefing_chars,
        "tests": tests, **full.transcript_facts(log, "claude"),
        "commit": pilot.SOURCES[task["repo"]][1], "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }  # fmt: skip
    with out.open("a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    marks = " ".join(f"{r}:{v[0]}" for r, v in verdicts.items())
    print(f"{name:52} exit {result['exit']:>3} {wall:>4}s  {marks}", flush=True)
    shutil.rmtree(tree, ignore_errors=True)
    return row


# -- before any run ----------------------------------------------------------------------


def coverage(work: Path) -> None:
    """For each task and arm, why each checked rule is or is not in the first briefing,
    on the import path. One prepared clone per arm and repository; no agent."""
    full.pin_claude(work)  # setup connects Claude Code with the pinned build
    exe = install_bitroot(work)
    rules = load_rules()
    totals: dict[str, dict[str, int]] = {}
    for arm in ("small", "large"):
        for repo in ("plane", "bitroot"):
            base = work / f"{arm}-{repo}"
            tree, home = base / "tree", base / "home"
            pilot.clone(repo, tree)
            write_rules_file(tree, rules[arm][repo])
            setup_bitroot(exe, tree, home, base / "fake-home")
            unanchored = unanchored_rules(home, tree, rules[arm][repo])
            for task in (t for t in tasks() if t["repo"] == repo):
                checked = {r["id"]: IMPORTED + r["title"] for r in rules[arm][repo]
                           if r["id"] in task["checks"]}  # fmt: skip
                found = diagnose(home, tree, pilot.PROMPT.format(task=task["task"]), checked,
                                 unanchored)  # fmt: skip
                cells = []
                for rule in task["checks"]:
                    stage, rank = found[rule]["stage"], found[rule]["rank"]
                    totals.setdefault(arm, {}).setdefault(stage, 0)
                    totals[arm][stage] += 1
                    cells.append(f"{rule} {stage}" + (f" #{rank}" if rank and rank > 8 else ""))
                print(f"{arm:5} {task['id']:28} " + "; ".join(cells), flush=True)
            if unanchored:
                print(f"{arm:5} {repo}: named files not anchored: {sorted(unanchored)}")
    for arm, counts in totals.items():
        print(arm, ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


# -- analysis (fixed in IMPORT_PLAN.md before the runs) ----------------------------------


def report(path: Path) -> None:
    every = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    rows = full.scored(every)
    print(f"{len(every)} attempts recorded, {len(every) - len(rows)} not scored; "
          f"{len(rows)} runs scored\n")  # fmt: skip
    print(f"{'arm':6} {'condition':10} runs  broken/checked  input tokens  first turn  cost")
    for arm, cond in CELLS:
        sel = [r for r in rows if r["arm"] == arm and r["condition"] == cond]
        if not sel:
            continue
        broken, checked = full.broken_rate(sel)
        tokens = statistics.median(r.get("input_tokens") or 0 for r in sel)
        first = statistics.median(r.get("first_input_tokens") or 0 for r in sel)
        cost = sum(r.get("cost_usd") or 0 for r in sel)
        print(f"{arm:6} {cond:10} {len(sel):>4}  {broken:>3}/{checked:<4}     "
              f"{tokens:>12,.0f}  {first:>10,.0f}  ${cost:.2f}")  # fmt: skip
    for arm, a in (("large", "bitroot"), ("small", "bitroot"), ("large", "both")):
        d, upper = full.paired_bootstrap(rows, arm, a, "rulesfile")
        x, y, p = full.sign_test(rows, arm, a, "rulesfile")
        print(f"{arm} {a} - rulesfile broken rate {d:+.3f} (one-sided 95% upper bound "
              f"{upper:+.3f}; not worse if <= +0.050); broken only with {a} {x}, only with "
              f"the rules file {y}, sign test p={p:.3f}")  # fmt: skip
    without = [r | {"rules": {k: v for k, v in r["rules"].items() if k != "P2"}} for r in rows]
    for r in without:
        r["broken"] = sum(v[0] == "broken" for v in r["rules"].values())
        r["followed"] = sum(v[0] == "followed" for v in r["rules"].values())
    d, upper = full.paired_bootstrap(without, "large", "bitroot", "rulesfile")
    print(f"  sensitivity, without P2: {d:+.3f} (upper bound {upper:+.3f})")
    leaks(rows)
    _breakdowns(rows)
    _retrieval(rows)


def leaks(rows: list[dict[str, Any]]) -> None:
    """The plan's leak test: in ``bitroot``, the first turn's input must look like
    ``none``'s, not like ``rulesfile``'s (which carries the whole CLAUDE.md)."""
    first: dict[tuple[str, str, str], list[int]] = {}
    for r in rows:
        if r.get("first_input_tokens"):
            first.setdefault((r["task"], r["arm"], r["condition"]), []).append(
                r["first_input_tokens"]
            )
    suspicious = []
    for (task, arm, cond), values in first.items():
        if cond != "bitroot":
            continue
        loaded = first.get((task, arm, "rulesfile"))
        bare = first.get((task, "small", "none"))
        if loaded and bare:
            mid = (statistics.median(loaded) + statistics.median(bare)) / 2
            if arm == "large" and max(values) > mid:
                suspicious.append(f"{task} {arm}")
    print("\nleak test (bitroot's first turn closer to the rules file than to none):",
          ", ".join(suspicious) or "none")  # fmt: skip


def _breakdowns(rows: list[dict[str, Any]]) -> None:
    by_id = {t["id"]: t for t in tasks()}
    small = json.loads((SUITE / "rules_import.json").read_text())
    severity = {r["id"]: r.get("severity", "?") for repo in ("plane", "bitroot")
                for r in small[repo]}  # fmt: skip
    keys = {
        "repo": lambda r, _rule: [r["repo"]],
        "category": lambda r, _rule: by_id[r["task"]].get("categories", []),
        "severity": lambda _r, rule: [severity.get(rule, "?")],
    }
    for name, key in keys.items():
        table: dict[tuple[str, str, str], list[int]] = {}
        for r in rows:
            for rule, (v, _) in r["rules"].items():
                if v == "n/a":
                    continue
                for k in key(r, rule):
                    cell = table.setdefault((k, r["arm"], r["condition"]), [0, 0])
                    cell[0] += v == "broken"
                    cell[1] += 1
        print(f"\nbroken/applicable by {name}:")
        for (k, arm, cond), (b, n) in sorted(table.items()):
            print(f"  {k:18} {arm:5} {cond:9} {b:>3}/{n}")


def _retrieval(rows: list[dict[str, Any]]) -> None:
    print("\nretrieval (runs with Bitroot):")
    for arm, cond in CELLS:
        sel = [r for r in rows if r["arm"] == arm and r["condition"] == cond]
        if cond not in BITROOT_CONDITIONS or not sel:
            continue
        checked = sum(len(r["rules"]) for r in sel)
        got = sum(len(set(r.get("received", [])) & set(r["rules"])) for r in sel)
        stages: dict[str, int] = {}
        for r in sel:
            for rule in r["rules"]:
                stage = r.get("retrieval", {}).get(rule, {}).get("stage", "?")
                stages[stage] = stages.get(stage, 0) + 1
        chars = statistics.median(r.get("briefing_chars", 0) for r in sel)
        print(f"  {arm:5} {cond:8} received {got}/{checked}; briefing median {chars:,.0f} "
              "chars; " + ", ".join(f"{k} {v}" for k, v in sorted(stages.items())))  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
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
    args = parser.parse_args()
    if args.cmd == "run":
        only = set(args.tasks.split(",")) if args.tasks else None
        reps, label = args.reps, args.label
        if args.pilot:
            only, reps, label = set(PILOT_TASKS), 1, "exploratory"
        if only is not None and label == "confirmatory":
            raise SystemExit("a subset of tasks is exploratory: pass --label exploratory")
        run(args.work.resolve(), args.out.resolve(), reps, only, label)
    elif args.cmd == "coverage":
        coverage(args.work.resolve())
    elif args.cmd == "report":
        report(args.file)


if __name__ == "__main__":
    main()
