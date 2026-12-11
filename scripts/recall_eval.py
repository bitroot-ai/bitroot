"""Offline recall evaluation: does the hook's first briefing hold the rules a task
needs, and how many rules it shows do not apply? (ADR 0035)

A suite is a directory with `fixture/` (a project), `rules.json` (team rules with the
files they are anchored to), `tasks.json` (each task with `expected`, `also` and
`relevant` rule ids) and optionally `scale.py` (`build(tree)` and `rules()` for the
scale variant). No agent runs and nothing is judged by a model: the briefing is made
by the same code path as `bitroot hook`, and rules are matched by title.

    uv run python scripts/recall_eval.py run --suite scripts/recall_holdout \\
        --variant scale --out docs/benchmarks/recall-holdout-scale.jsonl
    uv run python scripts/recall_eval.py report docs/benchmarks/recall-holdout-scale.jsonl

`run` refuses to overwrite an existing output file: a held-out result is recorded
once (see the suite's README).

`--import named|bare` (ADR 0048) writes the rules into the project's CLAUDE.md, one
section each, and loads them with Bitroot's own import, as `bitroot setup` does: the
way most users' rules arrive. ``named``: a rule about files says so ("Applies to
`pay/api.py`."); ``bare``: no rule names a file. High-severity rules say
"Severity: high." Without the option, rules are added directly with their anchors, as
for every recorded result before ADR 0048.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
from agent_bench import PROMPT

RULE_PREFIX = "- "
CODE_TITLE = "Code to look at first"
GIT_ENV = {
    "GIT_AUTHOR_NAME": "clinic team",
    "GIT_AUTHOR_EMAIL": "team@example.com",
    "GIT_COMMITTER_NAME": "clinic team",
    "GIT_COMMITTER_EMAIL": "team@example.com",
}


# -- scoring (pure; tested in tests/test_recall_eval.py) --------------------------------


def shown_titles(briefing: str) -> list[str]:
    """Titles of the rules in a briefing, in order. Rule lines look like
    `- kind: title [needs review] — body`; code pointers come after CODE_TITLE."""
    titles = []
    for line in briefing.splitlines():
        if line.startswith(CODE_TITLE):
            break
        if not line.startswith(RULE_PREFIX) or ": " not in line:
            continue
        title = line[len(RULE_PREFIX) :].split(": ", 1)[1]
        title = title.split(" — ", 1)[0].removesuffix(" [needs review]")
        titles.append(title)
    return titles


def score(task: dict[str, Any], shown: list[str]) -> dict[str, Any]:
    """Compare the rule ids shown with the task's labels."""
    expected, also = list(task["expected"]), list(task.get("also", []))
    allowed = set(expected) | set(also) | set(task.get("relevant", []))
    applicable = expected + also
    return {
        "hit": all(r in shown for r in expected),
        "expected_shown": [r for r in expected if r in shown],
        "also_shown": [r for r in also if r in shown],
        "applicable_shown": sum(1 for r in applicable if r in shown),
        "applicable": len(applicable),
        "false_positives": [r for r in shown if r not in allowed],
        "shown": len(shown),
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "summary": True,
        "tasks": len(rows),
        "hits": sum(r["hit"] for r in rows),
        "applicable_shown": sum(r["applicable_shown"] for r in rows),
        "applicable": sum(r["applicable"] for r in rows),
        "false_positives": sum(len(r["false_positives"]) for r in rows),
        "rules_shown": sum(r["shown"] for r in rows),
        "briefing_chars_median": sorted(r["briefing_chars"] for r in rows)[len(rows) // 2],
    }


# -- running ----------------------------------------------------------------------------


def _git(tree: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(tree), *args],
        check=True,
        capture_output=True,
        env={**os.environ, **GIT_ENV},
    )


def _load_scale(suite: Path) -> Any:
    spec = importlib.util.spec_from_file_location("suite_scale", suite / "scale.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


IMPORT_FILE = "CLAUDE.md"


def rules_file(rules: list[dict[str, Any]], named: bool) -> str:
    """The rules as a rules file, one ``##`` section per rule."""
    parts = ["# Team rules\n"]
    for r in rules:
        body = [r["body"]]
        if named and r["files"]:
            body.append("Applies to " + ", ".join(f"`{f}`" for f in r["files"]) + ".")
        if "severity:high" in r.get("tags", []):
            body.append("Severity: high.")
        parts.append(f"## {r['title']}\n\n" + " ".join(b for b in body if b) + "\n")
    return "\n".join(parts)


def _prepare(
    suite: Path, variant: str, work: Path, rules: list[dict[str, Any]], imported: str = ""
) -> Path:
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.domain.memory import MemoryKind, Provenance, SourceType
    from bitroot.services.memory import AnchorSpec, NewMemory

    tree = work / "project"
    shutil.copytree(suite / "fixture", tree)
    if variant == "scale":
        _load_scale(suite).build(tree)
    if imported:
        (tree / IMPORT_FILE).write_text(rules_file(rules, named=imported == "named"))
    _git(tree, "init", "-q", "-b", "main")
    _git(tree, "add", "-A")
    _git(tree, "commit", "-q", "-m", "fixture")
    with Core.open(Settings(home=work / "home")) as core:
        core.projects.init_project(tree)
        core.index.index_project(tree)
        if imported:
            core.memory_import.run(tree)
            return tree
        for r in rules:
            core.memory.add(
                tree,
                NewMemory(
                    kind=MemoryKind(r["kind"]),
                    title=r["title"],
                    body=r["body"],
                    provenance=Provenance(SourceType.HUMAN, "clinic team"),
                    anchors=[AnchorSpec(path=tree / f) for f in r["files"]],
                    tags=r.get("tags", []),  # e.g. severity:high (fifth set onwards)
                ),
            )
    return tree


def run(suite: Path, variant: str, out: Path, imported: str = "") -> list[dict[str, Any]]:
    from bitroot import __version__
    from bitroot.config import Settings
    from bitroot.interfaces.cli.hook import briefing_for

    if out.exists():
        sys.exit(f"{out} exists; a result is recorded once. Write to a new file.")
    rules: list[dict[str, Any]] = json.loads((suite / "rules.json").read_text())
    if variant == "scale":
        rules += _load_scale(suite).rules()
    tasks: list[dict[str, Any]] = json.loads((suite / "tasks.json").read_text())
    ids = {r["title"]: r["id"] for r in rules}
    if imported:
        ids = {f"{IMPORT_FILE}: {title}": rid for title, rid in ids.items()}
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    rows = []
    with tempfile.TemporaryDirectory(prefix="bitroot-recall-") as tmp:
        work = Path(tmp)
        tree = _prepare(suite, variant, work, rules, imported)
        settings = Settings(home=work / "home")
        for task in tasks:
            event = {"prompt": PROMPT.format(task=task["task"]), "cwd": str(tree), "session_id": ""}
            started = time.perf_counter()
            text = briefing_for(event, settings) or ""
            elapsed = round((time.perf_counter() - started) * 1000)
            titles = shown_titles(text)
            shown = [ids.get(t, f"?{t}") for t in titles]
            row = {"task": task["id"], **score(task, shown), "shown_ids": shown}
            row |= {"briefing_ms": elapsed, "briefing_chars": len(text), "briefing": text}
            rows.append(row)
            mark = "in" if row["hit"] else "MISSING"
            fps = ", ".join(row["false_positives"]) or "-"
            print(f"  {task['id']:18} {mark:7} shown {row['shown']}  false positives: {fps}")
    summary = summarise(rows) | {
        "suite": suite.name,
        "variant": variant + (f"-import-{imported}" if imported else ""),
        "rules": len(rules),
        "bitroot_version": __version__,
        "commit": commit,
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [*rows, summary]))
    _print_summary(summary)
    return rows


def _print_summary(s: dict[str, Any]) -> None:
    print(
        f"{s['suite']} {s['variant']} ({s['rules']} rules): target rule in the briefing "
        f"for {s['hits']}/{s['tasks']} tasks; applicable rules shown "
        f"{s['applicable_shown']}/{s['applicable']}; false positives "
        f"{s['false_positives']} of {s['rules_shown']} rules shown; median briefing "
        f"{s['briefing_chars_median']} characters"
    )


def report(path: Path) -> None:
    lines = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for row in lines:
        if row.get("summary"):
            _print_summary(row)
            continue
        mark = "in" if row["hit"] else "MISSING"
        fps = ", ".join(row["false_positives"]) or "-"
        also = ", ".join(row["also_shown"]) or "-"
        print(f"  {row['task']:18} {mark:7} also: {also:28} false positives: {fps}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build the suite's project and score every task once")
    r.add_argument("--suite", type=Path, required=True)
    r.add_argument("--variant", choices=("small", "scale"), default="scale")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--import", dest="imported", choices=("named", "bare"), default="")
    p = sub.add_parser("report", help="print a recorded result")
    p.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.suite.resolve(), args.variant, args.out.resolve(), args.imported)
    else:
        report(args.file)


if __name__ == "__main__":
    main()
