"""Generate the large arm's extra rules (FULL_PLAN.md): ~290 per repository.

Each rule is anchored to a real file of the repository at the evaluation commit. The
templates are ordinary team conventions (ownership, size, naming, docstrings, logging,
dependencies, …) chosen so that none contradicts or restates a checked rule (P1-P10,
B1-B10): nothing about time, permissions, UI text, HTTP calls, schema changes, error
classes, CLI options, layer imports, writing files, network, SQL, stores, UI primitives,
soft deletes, activity records or copyright headers.

Deterministic: a fixed seed and the files at a fixed commit. The output,
rules_extra.json, is what is frozen and reviewed; re-running gives the same file.

    uv run python scripts/real_eval/gen_rules_extra.py
"""

from __future__ import annotations

import json
import random
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = {
    "plane": (Path.home() / "Projects" / "plane", "c7a5afee6a"),
    "bitroot": (HERE.parents[1], "6d53c52"),
}
SEED = 7341
FILES_PER_REPO = 29
RULES_PER_FILE = 10

# kind, title, body. {path} the file, {stem} its name, {team} its owners, {n} a number.
# Python and TypeScript differ only where a word must ("print" vs "console.log").
COMMON = [
    ("note", "{path} is owned by the {team} team",
     "Ask someone on the {team} team to review changes to it."),
    ("convention", "Keep functions in {path} under {n} lines",
     "Split longer ones into named helpers; reviewers ask for it."),
    ("decision", "Keep the exported names of {path} as they are",
     "Other code imports them; add a new name rather than renaming one."),
    ("convention", "Constants in {stem} are UPPER_CASE and defined at the top of the file",
     "Readers look for them there."),
    ("note", "Changes to {path} get a line in the release notes",
     "Support reads the notes to answer questions about this area."),
    ("decision", "No new third-party dependency for {stem}",
     "Each new package needs a licence and security review first."),
    ("convention", "Prefer early returns over nested conditionals in {path}",
     "Deep nesting there has hidden bugs before."),
    ("note", "{path} is performance-sensitive",
     "Measure before and after a change to it; it runs on every request or index pass."),
    ("convention", "Comments in {path} explain why, not what",
     "The code says what; a comment that repeats it goes stale."),
    ("decision", "No module-level mutable state in {path}",
     "Shared state there broke parallel tests once."),
    ("convention", "Boolean helpers in {stem} are named is_… or has_…",
     "So a call site reads as a question."),
    ("note", "Bugs in {stem} are filed with the {team} label",
     "The {team} team triages that label every morning."),
]  # fmt: skip
PYTHON = [
    ("convention", "Public functions in {path} have a one-line docstring",
     "The first line is what tooling and reviewers read."),
    ("constraint", "No print() in {path}",
     "Use the module's logger so output can be filtered."),
    ("convention", "New functions in {path} have type hints",
     "mypy runs on this code; untyped functions are skipped."),
]  # fmt: skip
TYPESCRIPT = [
    ("convention", "Exported functions in {path} have explicit return types",
     "Inferred types changed silently when the code changed."),
    ("constraint", "No console.log in {path}",
     "Remove debugging output before review; the linter is set to warn."),
    ("convention", "Props of components in {path} are a named type",
     "Inline prop types are hard to reuse and to read in reviews."),
]  # fmt: skip


def files_at(repo: Path, commit: str) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    return out.splitlines()


def candidates(repo: str, paths: list[str]) -> list[list[str]]:
    """Groups of files to sample from, so each part of the code gets rules."""
    skip = re.compile(r"(^|/)(tests?|__tests__|migrations)/|__init__\.py$|\.test\.|\.spec\.")
    paths = [p for p in paths if not skip.search(p)]
    if repo == "plane":
        return [
            [p for p in paths if p.startswith("apps/api/plane/") and p.endswith(".py")],
            [p for p in paths if p.startswith("apps/web/") and p.endswith(".tsx")],
        ]
    return [[p for p in paths if p.startswith("src/bitroot/") and p.endswith(".py")]]


def team(repo: str, path: str) -> str:
    if repo == "plane":
        return "backend" if path.startswith("apps/api/") else "web app"
    return "interfaces" if "/interfaces/" in path else "core"


def rules_for(repo: str) -> list[dict]:
    source, commit = SOURCES[repo]
    rng = random.Random(f"{SEED}-{repo}")
    groups = candidates(repo, files_at(source, commit))
    chosen: list[str] = []
    for i, group in enumerate(groups):
        share = FILES_PER_REPO // len(groups) + (i < FILES_PER_REPO % len(groups))
        chosen += rng.sample(sorted(group), share)
    out = []
    for path in chosen:
        lang = PYTHON if path.endswith(".py") else TYPESCRIPT
        stem = Path(path).stem
        words = {"path": path, "stem": stem, "team": team(repo, path),
                 "n": rng.choice([30, 40, 50])}  # fmt: skip
        for j, (kind, title, body) in enumerate(rng.sample(COMMON + lang, RULES_PER_FILE)):
            out.append({
                "id": f"x-{re.sub(r'[^a-z0-9]+', '-', stem.lower())}-{len(out)}-{j}",
                "kind": kind, "title": title.format(**words), "body": body.format(**words),
                "files": [path],
            })  # fmt: skip
    return out


def main() -> None:
    data = {repo: rules_for(repo) for repo in SOURCES}
    path = HERE / "rules_extra.json"
    path.write_text(json.dumps(data, indent=1) + "\n")
    print(", ".join(f"{repo}: {len(rules)} rules" for repo, rules in data.items()), "->", path)


if __name__ == "__main__":
    main()
