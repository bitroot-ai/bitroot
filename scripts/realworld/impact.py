"""Change impact on real commits: Bitroot's prediction first, then the code's own answer.

For each commit C in COMMITS, a detached git worktree at C is indexed in its own
BITROOT_HOME and ``bitroot changes C^..C --json`` is run. The prediction (changed
symbols, known dependents, potentially affected files, related tests) is written to
docs/benchmarks/realworld-impact-predictions.jsonl *before* any ground truth is read.

Ground truth comes from the code with git alone, independent of Bitroot:

1. Changed names: the function/class/method names git puts in each hunk header
   (built-in diff drivers for Python, Java, Rust; a declaration pattern for TS/JS),
   plus names declared on added or removed lines.
2. Direct dependents: other files of the same language family that mention a changed
   name as a whole word (``git grep -w``). Names found in more than GENERIC files
   are too common to judge and are left out (listed as ambiguous).
3. Two hops: in the changed files, the enclosing function of each mention
   (``git grep -p``) is followed once more the same way, as Bitroot walks depth 2.
4. Tests: test files among those dependents, plus test files the commit changed.

A name match over-approximates real use (same name, different thing) and misses
dynamic dispatch through untyped names; the report says which. Predicted files that
the ground truth does not contain are "unconfirmed", not wrong by definition.

    python scripts/realworld/impact.py   → realworld-impact-predictions.jsonl, realworld-impact.json
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, RW_ROOT, repo_path, run

COMMITS = {
    "polar": ["0c26f7c", "35f5e7e", "dc39c7f"],
    "nest": ["1d4240e", "61580e2", "3b04bb2"],
    "excalidraw": ["f4e5226", "542ad76", "2c3dcc0"],
    "halo": ["4e3e9da", "e5a852db", "f120863e"],
    "ripgrep": ["b674410", "9c49a25", "8bc7a7a"],
}
GENERIC = 60
FAMILY = {
    ".py": "py",
    ".ts": "js",
    ".tsx": "js",
    ".js": "js",
    ".jsx": "js",
    ".mts": "js",
    ".mjs": "js",
    ".java": "java",
    ".rs": "rs",
    ".vue": "js",
}
TEST_RX = re.compile(
    r"(^|/)(tests?|__tests__|spec)(/|$)|[._-](test|spec)\.[a-z]+$|Test\.java$|(^|/)test_[^/]+\.py$"
)
DECL = re.compile(
    r"(?:def|class|fn|function|interface|enum|struct|trait|impl|type)\s+([A-Za-z_]\w*)"
    r"|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\(|function)"
    r"|^\s*(?:public|private|protected|static|async|override|readonly|\s)*\s*([A-Za-z_]\w*)\s*\([^)]*\)\s*[:{]"
    r"|(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?"
    r"[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\("
)
NOT_NAMES = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
    "constructor",
    "function",
    "else",
    "super",
    "this",
    "self",
    "main",
    "test",
    "it",
    "describe",
    "expect",
    "beforeEach",
    "afterEach",
    "get",
    "set",
    "run",
    "init",
    "default",
    "value",
    "string",
    "number",
    "boolean",
    "async",
    "await",
}
ATTRS = (
    "*.py diff=python\n*.java diff=java\n*.rs diff=rust\n"
    "*.ts diff=tsx\n*.tsx diff=tsx\n*.js diff=tsx\n"
)
TS_FUNC = (
    r"^[[:space:]]*((export|async|public|private|protected|static|function|const|class"
    r"|interface|abstract)[[:space:]].*)$"
)


def git(wt: Path, *args: str) -> str:
    attrs = RW_ROOT / "impact" / "gitattributes"
    attrs.write_text(ATTRS)
    cmd = [
        "git",
        "-c",
        f"core.attributesFile={attrs}",
        "-c",
        f"diff.tsx.xfuncname={TS_FUNC}",
        "-C",
        str(wt),
        *args,
    ]
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def fam(path: str) -> str | None:
    return FAMILY.get(Path(path).suffix.lower())


HEADER_FN = re.compile(r"\b([A-Za-z_]\w*)\s*(?:<[^()]*>)?\s*\(")


def header_name(text: str) -> set[str]:
    """The function a hunk header names: its declaration, else the first NAME( in it."""
    found = names_in(text)
    if found:
        return found
    for m in HEADER_FN.finditer(text):
        if m.group(1) not in NOT_NAMES and len(m.group(1)) >= 3:
            return {m.group(1)}
    return set()


def names_in(text: str) -> set[str]:
    out = set()
    for m in DECL.finditer(text):
        n = next((g for g in m.groups() if g), None)
        if n and n not in NOT_NAMES and len(n) >= 3:
            out.add(n)
    return out


def setup(name: str, sha: str) -> tuple[Path, Path, str]:
    full = subprocess.run(
        ["git", "-C", str(repo_path(name)), "rev-parse", sha],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    wt = RW_ROOT / "impact" / f"{name}-{sha}"
    h = RW_ROOT / "homes-impact" / f"{name}-{sha}"
    if not wt.exists():
        subprocess.run(
            ["git", "-C", str(repo_path(name)), "worktree", "add", "-q", "--detach", str(wt), full],
            check=True,
        )
    if h.exists():
        shutil.rmtree(h)
    h.mkdir(parents=True)
    return wt, h, full


def predict(name: str, sha: str) -> dict[str, Any]:
    wt, h, full = setup(name, sha)
    run(["init", str(wt)], name, home_dir=h)
    idx = run(["index", str(wt), "--json"], name, home_dir=h)
    out = run(
        ["changes", f"{full}^..{full}", "-p", str(wt), "--json", "--limit", "500"], name, home_dir=h
    )
    rep = json.loads(out["stdout"])
    changed = [f["path"] for f in rep["files"]]
    pred = {
        "repo": name,
        "commit": full,
        "subject": rep.get("subject"),
        "latency_s": out["wall_s"],
        "index_s": idx["wall_s"],
        "changed_files": changed,
        "changed_symbols": [
            s["path"] + "::" + s["qualified_name"] + f" ({s['change']})"
            for f in rep["files"]
            for s in f.get("symbols", [])
        ],
        "files_not_analysed": [
            f["path"] + ": " + str(f.get("note")) for f in rep["files"] if not f.get("analysed")
        ],
        "known": sorted({i["path"] for i in rep["known"]} - set(changed)),
        "known_same_file": sorted(
            {i["path"] + "::" + str(i.get("symbol")) for i in rep["known"] if i["path"] in changed}
        ),
        "potential": sorted({i["path"] for i in rep["potential"]} - set(changed)),
        "tests": sorted({i["path"] for i in rep["tests"]}),
        "warnings": rep.get("warnings"),
        "totals": rep.get("totals"),
    }
    return pred


def truth(name: str, sha: str, pred: dict[str, Any]) -> dict[str, Any]:
    wt = RW_ROOT / "impact" / f"{name}-{sha}"
    full = pred["commit"]
    changed = git(wt, "diff", "--name-only", f"{full}^", full).split()
    # Names from the changed source only: names declared in a commit's new tests are
    # test cases, not code anything else depends on.
    diff = git(
        wt,
        "diff",
        "-U0",
        f"{full}^",
        full,
        "--",
        *[c for c in changed if fam(c) and not TEST_RX.search(c)],
    )
    names: set[str] = set()
    for line in diff.splitlines():
        if line.startswith("@@"):
            names |= header_name(line.split("@@")[-1])
        elif line[:1] in "+-" and not line.startswith(("+++", "---")):
            names |= names_in(line[1:])
    families = {fam(c) for c in changed if fam(c)}
    tracked = [p for p in git(wt, "ls-files").splitlines() if fam(p) in families]

    def users(n: str) -> list[str] | None:
        hits = [
            p
            for p in git(
                wt,
                "grep",
                "-l",
                "-w",
                "-F",
                n,
                "--",
                *[f"*{e}" for e, f in FAMILY.items() if f in families],
            ).splitlines()
        ]
        hits = [p for p in hits if p in set(tracked)]
        return None if len(hits) > GENERIC else hits

    ambiguous, direct = [], set()
    for n in sorted(names):
        u = users(n)
        if u is None:
            ambiguous.append(n)
        else:
            direct |= set(u)
    # Second hop: the function enclosing each mention inside the changed files.
    enclosing: set[str] = set()
    for c in changed:
        if not fam(c) or not (wt / c).exists() or TEST_RX.search(c):
            continue  # follow callers in the changed source, not in its tests
        for n in names:
            for line in git(wt, "grep", "-n", "-p", "-w", "-F", n, "--", c).splitlines():
                if re.match(r"^[^:]+=\d+=", line):  # header lines are PATH=LINE=TEXT
                    enclosing |= header_name(line.split("=", 2)[2])
    # Functions and methods only: a class or type as the "enclosing" context would
    # widen the second hop to every user of the class, which is not a call chain.
    enclosing = {n for n in enclosing - names if n[:1].islower() or n[:1] == "_"}
    hop2: set[str] = set()
    for n in sorted(enclosing):
        u = users(n)
        if u is None:
            ambiguous.append(n)
        else:
            hop2 |= set(u)
    cs = set(changed)
    direct -= cs
    hop2 = hop2 - cs - direct
    is_test = lambda p: bool(TEST_RX.search(p))  # noqa: E731
    gt_tests = {p for p in direct if is_test(p)} | {c for c in changed if is_test(c) and fam(c)}
    return {
        "names": sorted(names),
        "enclosing": sorted(enclosing),
        "ambiguous": sorted(set(ambiguous)),
        "direct": sorted(direct),
        "hop2": sorted(hop2),
        "tests": sorted(gt_tests),
        "commit_tests": sorted(c for c in changed if is_test(c) and fam(c)),
        "commit_source": sorted(c for c in changed if fam(c) and not is_test(c)),
    }


def score(pred: dict[str, Any], gt: dict[str, Any]) -> dict[str, Any]:
    is_test = lambda p: bool(TEST_RX.search(p))  # noqa: E731
    known = {p for p in pred["known"] if not is_test(p)}
    pot = {p for p in pred["potential"] if not is_test(p)}
    direct = {p for p in gt["direct"] if not is_test(p)}
    hop2 = {p for p in gt["hop2"] if not is_test(p)}
    both = direct | hop2
    tests_pred = set(pred["tests"]) | {p for p in pred["known"] + pred["potential"] if is_test(p)}
    ratio = lambda a, b: f"{a}/{b}"  # noqa: E731
    return {
        "known_confirmed": ratio(len(known & both), len(known)),
        "potential_confirmed": ratio(len(pot & both), len(pot)),
        "direct_recall": ratio(len((known | pot) & direct), len(direct)),
        "two_hop_recall": ratio(len((known | pot) & hop2), len(hop2)),
        "tests_recall": ratio(len(tests_pred & set(gt["tests"])), len(gt["tests"])),
        "commit_tests_predicted": ratio(
            len(tests_pred & set(gt["commit_tests"])), len(gt["commit_tests"])
        ),
        "unconfirmed_known": sorted(known - both)[:10],
        "unconfirmed_potential": sorted(pot - both)[:10],
        "missed_direct": sorted(direct - known - pot)[:15],
    }


def main() -> None:
    preds_path = BENCH / "realworld-impact-predictions.jsonl"
    only = sys.argv[1:]
    preds: list[dict[str, Any]] = []
    if not only:
        preds_path.write_text("")
    for name, shas in COMMITS.items():
        if only and name not in only:
            continue
        for sha in shas:
            p = predict(name, sha)
            with preds_path.open("a") as fh:  # recorded before any ground truth is computed
                fh.write(json.dumps(p, sort_keys=True) + "\n")
            preds.append(p)
            print("predicted", name, sha, p["totals"], flush=True)
    results = []
    for p in preds:
        gt = truth(
            p["repo"],
            p["commit"][: len(next(s for s in COMMITS[p["repo"]] if p["commit"].startswith(s)))],
            p,
        )
        s = score(p, gt)
        results.append({"prediction": p, "truth": gt, "score": s})
        print(p["repo"], p["commit"][:8], json.dumps({k: v for k, v in s.items() if "/" in str(v)}))
    out = BENCH / "realworld-impact.json"
    prev = json.loads(out.read_text()) if out.exists() and only else []
    prev = [r for r in prev if r["prediction"]["repo"] not in only] + results
    out.write_text(json.dumps(prev, indent=2) + "\n")


if __name__ == "__main__":
    main()
