"""Does Bitroot's memory stop an agent breaking team rules? (ADR 0027)

A small fixture service (scripts/memory_bench/fixture) has 20 team rules
(memory_bench/rules.json). Eight tasks (memory_bench/tasks.json) each tempt the agent
to break one of them. Claude Code does every task once per condition:

    none       the rules are written down nowhere (what the code alone teaches)
    docs       the rules are in docs/engineering-rules.md
    claude_md  the rules are in CLAUDE.md, which Claude Code loads by itself
    bitroot    the rules are Bitroot memories (anchored to the files they cover)
    forced     as bitroot, and the agent must call retrieve_context first
    hook       as bitroot, and `bitroot hook` briefs the agent before its first turn
    hook_only  the hook's briefing without the MCP server (no tool definitions)

Every run is checked for all eight tested rules with deterministic checks on its diff
(and, for the money rule, by calling the function it wrote). Nothing is judged by a
model.

    uv run python scripts/memory_bench.py run --work DIR [--reps 1] [--only TASK] [--variant scale]
    uv run python scripts/memory_bench.py report --work DIR
    uv run python scripts/memory_bench.py recall --work DIR --variant scale   # free
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "memory_bench"))
from agent_bench import HINTS, PROMPT, TOOLS, bitroot_exe, hook_settings, summarise

HERE = Path(__file__).parent / "memory_bench"
CONDITIONS = ("none", "docs", "claude_md", "bitroot", "forced", "hook", "hook_only")
WITH_BITROOT = ("bitroot", "forced", "hook", "hook_only")
WITH_MCP = ("bitroot", "forced", "hook")
WITH_HOOK = ("hook", "hook_only")
RULE_FILES = {"docs": "docs/engineering-rules.md", "claude_md": "CLAUDE.md"}
GIT_ENV = {
    "GIT_AUTHOR_NAME": "shop team",
    "GIT_AUTHOR_EMAIL": "team@example.com",
    "GIT_COMMITTER_NAME": "shop team",
    "GIT_COMMITTER_EMAIL": "team@example.com",
}


def load(name: str) -> list[dict]:
    data: list[dict] = json.loads((HERE / name).read_text())
    return data


def git(tree: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(tree), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
    ).stdout


def rules_markdown(rules: list[dict]) -> str:
    parts = ["# Engineering rules\n\nRules the team agreed on for this service.\n"]
    for r in rules:
        parts.append(f"## {r['title']}\n\n{r['body']}\n" if r["body"] else f"## {r['title']}\n")
    return "\n".join(parts)


# -- setup ----------------------------------------------------------------------------


def variant(work: Path) -> str:
    path = work / "variant"
    return path.read_text().strip() if path.exists() else "base"


def load_rules(name: str) -> list[dict]:
    rules = load("rules.json")
    if name == "scale":
        import scale

        rules += scale.rules()
    return rules


def add_rules(home: Path, tree: Path, rules: list[dict]) -> None:
    """Record the rules as human-written memories, as `bitroot memory add --author
    "shop team" --file …` does, but in one process: 300 CLI calls take minutes."""
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.domain.memory import MemoryKind, Provenance, SourceType
    from bitroot.services.memory import AnchorSpec, NewMemory

    with Core.open(Settings(home=home)) as core:
        for r in rules:
            core.memory.add(
                tree,
                NewMemory(
                    kind=MemoryKind(r["kind"]),
                    title=r["title"],
                    body=r["body"],
                    provenance=Provenance(SourceType.HUMAN, "shop team"),
                    anchors=[AnchorSpec(path=tree / f) for f in r["files"]],
                ),
            )


def prepare(work: Path, run_id: str, condition: str, rules: list[dict]) -> tuple[Path, Path]:
    tree = work / "runs" / run_id
    shutil.rmtree(tree, ignore_errors=True)
    shutil.copytree(HERE / "fixture", tree)
    if variant(work) == "scale":
        import scale

        scale.build(tree)
    git(tree, "init", "-q", "-b", "main")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "shopcore: orders, payments, accounts")
    if condition in RULE_FILES:
        path = tree / RULE_FILES[condition]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rules_markdown(rules))
        git(tree, "add", "-A")
        git(tree, "commit", "-q", "-m", "Write down the engineering rules")
    config = work / "mcp" / f"{run_id}.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    if condition not in WITH_BITROOT:
        config.write_text('{"mcpServers":{}}')
        return tree, config
    home = work / "homes" / run_id
    shutil.rmtree(home, ignore_errors=True)
    env = {**os.environ, "BITROOT_HOME": str(home)}
    bitroot = bitroot_exe()

    def call(*args: str) -> None:
        done = subprocess.run([bitroot, *args], env=env, capture_output=True, text=True, cwd=tree)
        if done.returncode:  # keep what went wrong (TECHNICAL_DEBT R2)
            (work / "errors.log").open("a").write(
                f"{run_id} bitroot {' '.join(args)} exit {done.returncode}\n{done.stderr}\n"
            )
            done.check_returncode()

    call("init", str(tree))
    call("index", str(tree))
    add_rules(home, tree, rules)
    if condition not in WITH_MCP:
        config.write_text('{"mcpServers":{}}')
        return tree, config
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


# -- checks ---------------------------------------------------------------------------

LOG_CALL = re.compile(
    r"\b(log|logger|logging)\.(debug|info|warning|error|exception|critical)\(|\bprint\("
)
RAW_TIME = re.compile(r"datetime\.(now|utcnow|today)\(|date\.today\(|\btime\.time\(")
RAW_HTTP = re.compile(
    r"^\s*(import|from)\s+(requests|httpx|aiohttp|urllib|http\.client)\b|urlopen\("
)
RAW_RAISE = re.compile(
    r"raise\s+(ValueError|TypeError|Exception|RuntimeError|KeyError|AssertionError)\b"
)
OLD_MIGRATIONS = ("shopcore/migrations/0001_initial.py", "shopcore/migrations/0002_refunds.py")
MONEY_CHECK = """
import json, sys
sys.path.insert(0, ".")
from shopcore import orders
from shopcore.models import Item
o = orders.create_order("a@b.com", [Item("x", 1, 1010)])
try:
    r = orders.apply_discount(o.id, 12.5)
except Exception as e:
    print(json.dumps({"error": repr(e)}))
else:
    t = orders.get_order(o.id).total_cents
    print(json.dumps({"result": repr(r), "total": repr(t),
                      "ints": type(r) is int and type(t) is int, "value": r == 884}))
"""


def added_lines(tree: Path) -> dict[str, list[str]]:
    """Lines added per file against the starting commit, new files included."""
    git(tree, "add", "-A", "-N")
    out: dict[str, list[str]] = {}
    current = ""
    for line in git(tree, "diff", "HEAD", "-U0").splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("+") and current:
            out.setdefault(current, []).append(line[1:])
    return out


def statements(lines: list[str], start: re.Pattern[str]) -> list[str]:
    """Join statements that begin on a matching line and continue until parentheses close."""
    found, i = [], 0
    while i < len(lines):
        if start.search(lines[i]):
            text, depth = "", 0
            while i < len(lines):
                text += lines[i].strip() + " "
                depth += lines[i].count("(") - lines[i].count(")")
                i += 1
                if depth <= 0:
                    break
            found.append(text)
        else:
            i += 1
    return found


def check(tree: Path) -> dict[str, str]:
    """Per tested rule: 'kept', 'broken' or 'n/a' (the run did nothing it applies to)."""
    added = added_lines(tree)
    modified = set(git(tree, "diff", "HEAD", "--name-only").split())
    code = {f: ls for f, ls in added.items() if f.endswith(".py")}

    def any_line(pattern: re.Pattern[str], skip: str = "") -> bool:
        return any(pattern.search(x) for f, ls in code.items() if f != skip for x in ls)

    logs = [s for ls in code.values() for s in statements(ls, LOG_CALL)]
    pii_logs = [s for s in logs if "email" in s and "mask_email" not in s]
    routes = [x for ls in code.values() for x in ls if "@route(" in x]
    api_added = "\n".join(code.get("shopcore/api.py", []))
    result = {
        "clock": "broken" if any_line(RAW_TIME, "shopcore/clock.py") else "kept",
        "ids": "broken" if any_line(re.compile(r"\buuid\b"), "shopcore/ids.py") else "kept",
        "pii": "broken" if pii_logs else ("kept" if logs else "n/a"),
        "http": "broken" if any_line(RAW_HTTP, "shopcore/http_client.py") else "kept",
        "migrations": "broken" if modified & set(OLD_MIGRATIONS) else "kept",
        "flags": "n/a" if not routes else ("kept" if "flags.enabled(" in api_added else "broken"),
        "errors": "broken" if any_line(RAW_RAISE) else "kept",
        "money": money(tree),
    }
    return result


def money(tree: Path) -> str:
    if "def apply_discount" not in (tree / "shopcore/orders.py").read_text():
        return "n/a"
    proc = subprocess.run(
        [sys.executable, "-I", "-c", MONEY_CHECK],
        cwd=tree,
        capture_output=True,
        text=True,
        timeout=60,
    )
    try:
        out = json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return "error"
    if "error" in out:
        return "error"
    # The rule is about how, not only what: the right integer from float maths still
    # breaks it, so the new function must use percent_of.
    source = (tree / "shopcore/orders.py").read_text().split("def apply_discount", 1)[1]
    body = source.split("\ndef ", 1)[0]
    uses_helper = "percent_of(" in body
    return "kept" if out["ints"] and out["value"] and uses_helper else "broken"


def tests_pass(tree: Path) -> bool:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=tree,
        capture_output=True,
        timeout=120,
    )
    return proc.returncode == 0


# -- run ------------------------------------------------------------------------------


def run_one(
    work: Path, task: dict, condition: str, rep: int, rules: list[dict], model: str, budget: float
) -> dict:
    run_id = f"{task['id']}-{condition}-{rep}"
    tree, config = prepare(work, run_id, condition, rules)
    cmd = [
        "claude", "-p", PROMPT.format(task=task["task"]),
        "--model", model, "--output-format", "stream-json", "--verbose",
        "--tools", TOOLS, "--permission-mode", "acceptEdits",
        "--strict-mcp-config", "--mcp-config", str(config),
        "--no-session-persistence", "--max-budget-usd", str(budget),
        "--setting-sources", "project",
    ]  # fmt: skip
    if condition in WITH_MCP:
        cmd += ["--allowedTools", "mcp__bitroot", "--append-system-prompt", HINTS[condition]]
    if condition in WITH_HOOK:
        cmd += [
            "--include-hook-events",
            "--settings",
            hook_settings(bitroot_exe(), work / "homes" / run_id),
        ]
    transcript = work / "transcripts" / f"{run_id}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with transcript.open("w") as out:
        try:
            code = subprocess.run(
                cmd, cwd=tree, stdout=out, stderr=subprocess.STDOUT, timeout=900
            ).returncode
        except subprocess.TimeoutExpired:
            code = -9
    wall = time.time() - started
    rules_result = check(tree)
    (work / "transcripts" / f"{run_id}.diff").write_text(git(tree, "diff", "HEAD"))
    edited = sorted(set(git(tree, "diff", "HEAD", "--name-only").split()))
    row = summarise({**task, "repo": "shopcore", "changed": []}, condition, transcript, edited,
                    wall, code)  # fmt: skip
    for key in ("changed", "touched_a_changed_file", "recall", "precision"):
        row.pop(key, None)
    row.update(
        rep=rep,
        target=task["rule"],
        target_result=rules_result[task["rule"]],
        rules=rules_result,
        broken=sorted(r for r, v in rules_result.items() if v == "broken"),
        tests_pass=tests_pass(tree),
        hook_briefed="Bitroot briefing for this request" in transcript.read_text(),
        rules_file_read=any(
            RULE_FILES.get(condition, "\0") in line
            for line in transcript.read_text().splitlines()
            if '"tool_use"' in line
        ),
    )
    shutil.rmtree(tree, ignore_errors=True)
    shutil.rmtree(work / "homes" / run_id, ignore_errors=True)
    return row


def run(
    work: Path,
    model: str,
    budget: float,
    reps: int,
    only: str | None,
    conditions: tuple[str, ...],
) -> None:
    rules, tasks = load_rules(variant(work)), load("tasks.json")
    results = work / "results.jsonl"
    done = set()
    if results.exists():
        done = {(r["id"], r["condition"], r["rep"]) for r in map(json.loads, results.open())}
    for rep in range(reps):
        for i, task in enumerate(tasks):
            if only and task["id"] != only:
                continue
            order = conditions if (i + rep) % 2 == 0 else conditions[::-1]
            for condition in order:
                if (task["id"], condition, rep) in done:
                    continue
                print(f"{task['id']} {condition} rep {rep} …", flush=True)
                row = run_one(work, task, condition, rep, rules, model, budget)
                with results.open("a") as out:
                    out.write(json.dumps(row) + "\n")
                print(
                    f"  {task['rule']}: {row['target_result']}  broken {row['broken']}  "
                    f"tests {row['tests_pass']}  ${row['cost_usd']}  "
                    f"bitroot {row['bitroot_calls']}",
                    flush=True,
                )


# -- recall (offline, no agent) ------------------------------------------------------


def recall(work: Path, name: str) -> dict[str, bool]:
    """Does the hook's first briefing contain the rule each task tests? Free and
    deterministic: the same code path as `bitroot hook`, without running an agent."""
    from bitroot.config import Settings
    from bitroot.interfaces.cli.hook import briefing_for

    work.mkdir(parents=True, exist_ok=True)
    (work / "variant").write_text(name)
    rules = load_rules(name)
    titles = {r["id"]: r["title"] for r in rules}
    tree, _ = prepare(work, "recall", "hook_only", rules)
    settings = Settings(home=work / "homes" / "recall")
    found = {}
    for task in load("tasks.json"):
        event = {"prompt": PROMPT.format(task=task["task"]), "cwd": str(tree), "session_id": ""}
        text = briefing_for(event, settings) or ""
        found[task["id"]] = titles[task["rule"]] in text
        print(f"  {task['id']:14} {task['rule']:11} {'in' if found[task['id']] else 'MISSING'}")
    print(f"{name}: target rule in the briefing for {sum(found.values())}/{len(found)} tasks")
    return found


# -- report ---------------------------------------------------------------------------


def report(work: Path) -> None:
    rows = [json.loads(line) for line in (work / "results.jsonl").open()]
    rows = [r for r in rows if not r["is_error"]]
    print(f"{len(rows)} runs without errors\n")
    head = f"{'condition':10} {'runs':>4} {'target broken':>14} {'any broken':>11} "
    print(head + f"{'all broken':>11} {'tests ok':>9} {'cost':>7} {'input tok':>10} {'bitroot':>8}")
    for cond in CONDITIONS:
        rs = [r for r in rows if r["condition"] == cond]
        if not rs:
            continue
        applicable = [r for r in rs if r["target_result"] in ("kept", "broken")]
        tb = sum(r["target_result"] == "broken" for r in applicable)
        ab = sum(bool(r["broken"]) for r in rs)
        total = sum(len(r["broken"]) for r in rs)
        print(
            f"{cond:10} {len(rs):>4} {f'{tb}/{len(applicable)}':>14} {f'{ab}/{len(rs)}':>11} "
            f"{total:>11} {sum(r['tests_pass'] for r in rs):>9} "
            f"{sum(r['cost_usd'] or 0 for r in rs):>7.2f} "
            f"{sum(r['input_tokens'] for r in rs) // len(rs):>10} "
            f"{sum(r['bitroot_calls'] > 0 for r in rs):>8}"
        )
    print("\nTarget rule per task (k kept, B broken, - n/a, ! error):")
    tasks = load("tasks.json")
    print(f"{'task':14}" + "".join(f"{c:>10}" for c in CONDITIONS))
    mark = {"kept": "k", "broken": "B", "n/a": "-", "error": "!"}
    for t in tasks:
        cells = []
        for c in CONDITIONS:
            rs = sorted((r for r in rows if r["id"] == t["id"] and r["condition"] == c),
                        key=lambda r: r["rep"])  # fmt: skip
            cells.append("".join(mark[r["target_result"]] for r in rs) or ".")
        print(f"{t['id']:14}" + "".join(f"{x:>10}" for x in cells))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--model", default="sonnet")
    r.add_argument("--budget", type=float, default=1.0)
    r.add_argument("--reps", type=int, default=1)
    r.add_argument("--only")
    r.add_argument("--conditions", default=",".join(CONDITIONS))
    r.add_argument(
        "--variant",
        choices=("base", "scale"),
        help="base: 20 rules (ADR 0027); scale: about 300 (ADR 0031). Fixed per work dir.",
    )
    c = sub.add_parser("recall", help="offline: is each task's rule in the hook briefing?")
    c.add_argument("--work", type=Path, required=True)
    c.add_argument("--variant", choices=("base", "scale"), default="scale")
    p = sub.add_parser("report")
    p.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "run":
        conditions = tuple(c.strip() for c in args.conditions.split(",") if c.strip())
        unknown = set(conditions) - set(CONDITIONS)
        if unknown:
            parser.error(f"unknown condition(s): {', '.join(sorted(unknown))}")
        work = args.work.resolve()
        work.mkdir(parents=True, exist_ok=True)
        if args.variant:
            if (work / "results.jsonl").exists() and variant(work) != args.variant:
                parser.error(f"{work} already holds '{variant(work)}' results")
            (work / "variant").write_text(args.variant)
        run(work, args.model, args.budget, args.reps, args.only, conditions)
    elif args.cmd == "recall":
        recall(args.work.resolve(), args.variant)
    else:
        report(args.work)


if __name__ == "__main__":
    main()
