# ruff: noqa  (measurement script; see README.md)
"""Offline test of demoting unreferenced code in briefing pointers (no agent).

Like commits.py, but records a deeper pool of code hits (30) and, for each, whether
anything in the project refers to that symbol: a relationship of any kind and any
resolution that targets it, or any call/import whose written name ends with its name.
score_deadcode.py then compares the current top 5 with re-ranked variants.

    uv run python scripts/pointer_eval/deadcode.py OUT.json REPO_PATH BASE [MAX_TASKS]
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.history import Interface

sys.path.insert(0, str(Path(__file__).parent))
from commits import git, tasks  # noqa: E402


def referenced_sets(core, tree):
    project = core.projects.find_project(tree)
    if not core.relationships.is_current(project):
        core.relationships.rebuild(project)
    rels = core.relationships._relationships.all(project.id)
    exact, names = set(), set()
    for r in rels:
        if r.target_path and r.target_symbol:
            exact.add((r.target_path, r.target_symbol))
            exact.add((r.target_path, r.target_symbol.split(".")[0]))
        last = r.target_name.replace("::", ".").replace("/", ".").split(".")[-1]
        if last:
            names.add(last)
    return exact, names, len(rels)


def main() -> None:
    out, repo, base = Path(sys.argv[1]), Path(sys.argv[2]).resolve(), sys.argv[3]
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    work = Path(tempfile.mkdtemp(prefix="dead-"))
    tree = work / "tree"
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(repo), str(tree)], check=True)
    git(tree, "checkout", "-q", "--detach", base)
    found = tasks(repo, base, limit)
    rows = []
    with Core.open(Settings(home=work / "home")) as core:
        core.projects.init_project(tree)
        core.index.index_project(tree)
        exact, names, nrel = referenced_sets(core, tree)
        print(repo.name, "relationships", nrel)
        for t in found:
            try:
                pkg = core.brief(tree, t["task"], Interface.HOOK, record=False, max_code=30,
                                 max_files=0, max_memories=0, max_related=0)
            except Exception as e:
                print("skip", t["sha"], e)
                continue
            code = []
            for h in pkg.code:
                name = h.title.rsplit("::", 1)[-1]
                short = name.split(".")[-1]
                ref = (h.path, name) in exact or (h.path, name.split(".")[0]) in exact or short in names
                code.append({"path": h.path, "score": h.score, "title": h.title,
                             "kind": h.symbol_kind, "referenced": ref})
            rows.append({**t, "code": code})
    shutil.rmtree(work, ignore_errors=True)
    out.write_text(json.dumps({"repo": repo.name, "base": base, "tasks": rows}, indent=1))
    print(repo.name, "tasks", len(rows))


if __name__ == "__main__":
    main()
