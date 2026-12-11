# ruff: noqa  (measurement script; see README.md)
"""Offline pointer benchmark from real commits (ADR 0059 work, no agent).

Index a repository at a base commit, then treat each later single-parent commit that
changes 1 to 8 parsed code files (all present at the base) as a task: its message is
the task text, and the files it changed are the ground truth. Records the briefing's
candidate code hits, file hits and related code for each task, with scores.

    uv run python scripts/pointer_eval/commits.py OUT.json REPO_PATH BASE [MAX_TASKS]
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.history import Interface
from bitroot.scanner.languages import detect_language

PARSED = {"python", "typescript", "javascript", "go"}  # as scripts/agent_bench.py

SKIP = re.compile(r"\b(merge|revert|bump|lint|format|prettier|typo|wip|release|chore)\b", re.I)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout


def tasks(repo: Path, base: str, limit: int) -> list[dict]:
    present = set(git(repo, "ls-tree", "-r", "--name-only", base).splitlines())
    out = []
    log = git(repo, "log", "--reverse", "--format=%H%x00%P%x00%s%x00%b%x01", f"{base}..HEAD")
    for entry in log.split("\x01"):
        parts = entry.strip("\n").split("\x00")
        if len(parts) < 4 or len(parts[1].split()) != 1:
            continue
        sha, _, subject, body = parts
        if SKIP.search(subject) or len(re.findall(r"[A-Za-z]{3,}", subject)) < 4:
            continue
        changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).split()
        code = [p for p in changed if detect_language(p) in PARSED]
        if not 1 <= len(code) <= 8 or not all(p in present for p in code):
            continue
        text = re.sub(
            r"\(#\d+\)|#\d+", "", subject + ("\n\n" + body.strip() if body.strip() else "")
        )
        out.append({"sha": sha[:10], "task": text[:2000], "changed": code})
    return out[:limit]


def main() -> None:
    out, repo, base = Path(sys.argv[1]), Path(sys.argv[2]).resolve(), sys.argv[3]
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    work = Path(tempfile.mkdtemp(prefix="ptr-"))
    tree = work / "tree"
    subprocess.run(
        ["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(tree)], check=True
    )
    git(tree, "checkout", "-q", "--detach", base)
    found = tasks(repo, base, limit)
    rows = []
    with Core.open(Settings(home=work / "home")) as core:
        core.projects.init_project(tree)
        core.index.index_project(tree)
        for t in found:
            try:
                pkg = core.brief(
                    tree,
                    t["task"],
                    Interface.HOOK,
                    record=False,
                    max_code=10,
                    max_files=10,
                    max_memories=0,
                    max_related=10,
                )
            except Exception as e:  # a task with no searchable words
                print("skip", t["sha"], e)
                continue
            rows.append(
                {
                    **t,
                    "code": [
                        {"path": h.path, "score": h.score, "title": h.title} for h in pkg.code
                    ],
                    "files": [{"path": h.path, "score": h.score} for h in pkg.files],
                    "related": [
                        {"path": r.path, "is_test": r.is_test, "reason": r.reason}
                        for r in pkg.related
                    ],
                }
            )
    shutil.rmtree(work, ignore_errors=True)
    out.write_text(json.dumps({"repo": repo.name, "base": base, "tasks": rows}, indent=1))
    print(repo.name, "tasks", len(rows))


if __name__ == "__main__":
    main()
