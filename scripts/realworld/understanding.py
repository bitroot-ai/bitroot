"""Understanding questions: does Bitroot's context package point at the right code?

For every question in questions.json, runs ``bitroot context --format json`` and lists
the distinct files it names (relevant code first, then relevant files, in order). A
question is answered at k when one of the expected files (chosen by reading the
source) is among the first k. No language model is involved: this measures whether
the context an agent would receive contains the code that answers the question.

Baseline without Bitroot: what a first ``grep`` would surface. Files are ranked by how
many of the question's words (3+ letters, stop words removed) they contain, counting
lines, plus a bonus when the word is in the path. It is a proxy for an agent's first
search, not a measure of what an agent would finally find.

    python scripts/realworld/understanding.py   → docs/benchmarks/realworld-understanding.json
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, HERE, git, repo_path, run

_STOP_WORDS = """
the and for how are does what where when why with into from its this that each one
get got done use used uses which there their them then than through before after
about over under between while some any all can could should would will
"""
STOP = frozenset(re.findall(r"[a-z]+", _STOP_WORDS))
KS = (1, 3, 5, 10)


def context_files(name: str, question: str) -> tuple[list[str], float, dict[str, Any]]:
    out = run(["context", question, "-p", str(repo_path(name)), "--format", "json"], name)
    pkg = json.loads(out["stdout"])
    files: list[str] = []
    for item in [*pkg.get("code", []), *pkg.get("files", []), *pkg.get("related", [])]:
        p = item.get("path")
        if p and p not in files:
            files.append(p)
    return files, out["wall_s"], pkg


def load_texts(name: str) -> dict[str, str]:
    root = repo_path(name)
    texts = {}
    for p in git(name, "ls-files", "-z").split("\0"):
        f = root / p
        if not p or not f.is_file() or f.stat().st_size > 1_000_000:
            continue
        data = f.read_bytes()
        if b"\0" in data[:4096]:
            continue
        texts[p] = data.decode("utf-8", "replace").lower()
    return texts


def grep_rank(texts: dict[str, str], question: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z]+", question.lower()) if len(w) >= 3 and w not in STOP]
    scores = []
    for path, text in texts.items():
        s = 0
        for w in set(words):
            n = text.count(w)
            if n:
                s += 1 + min(n, 20) / 20  # one point per word present, a little for repeats
            if w in path.lower():
                s += 2
        if s:
            scores.append((s, path))
    scores.sort(key=lambda t: (-t[0], t[1]))
    return [p for _, p in scores[:10]]


def first_rank(files: list[str], expected: list[str]) -> int | None:
    for i, f in enumerate(files, 1):
        if f in expected:
            return i
    return None


def main() -> None:
    questions = json.loads((HERE / "questions.json").read_text())
    results: dict[str, Any] = {}
    for name, qs in questions.items():
        if name.startswith("_") or (sys.argv[1:] and name not in sys.argv[1:]):
            continue
        texts = load_texts(name)
        rows = []
        for q in qs:
            files, wall, pkg = context_files(name, q["q"])
            base = grep_rank(texts, q["q"])
            row = {
                **q,
                "bitroot_files": files[:10],
                "bitroot_rank": first_rank(files, q["expected"]),
                "bitroot_files_total": len(files),
                "latency_s": wall,
                "routes": [
                    f"{r['method']} {r['route']} {r['path']}" for r in pkg.get("routes", [])
                ][:5],
                "grep_files": base,
                "grep_rank": first_rank(base, q["expected"]),
            }
            rows.append(row)
            print(f"{name:10} b={row['bitroot_rank']!s:4} g={row['grep_rank']!s:4} {q['q'][:70]}")
        results[name] = rows
    summary: dict[str, Any] = {}
    for label, rows in [*results.items(), ("all", [r for rs in results.values() for r in rs])]:
        summary[label] = {
            "questions": len(rows),
            **{
                f"bitroot_hit@{k}": sum(
                    1 for r in rows if r["bitroot_rank"] and r["bitroot_rank"] <= k
                )
                for k in KS
            },
            **{
                f"grep_hit@{k}": sum(1 for r in rows if r["grep_rank"] and r["grep_rank"] <= k)
                for k in KS
            },
            "median_latency_s": round(statistics.median(r["latency_s"] for r in rows), 3),
        }
    from common import HOME_TAG

    (BENCH / f"realworld-understanding{HOME_TAG}.json").write_text(
        json.dumps({"summary": summary, "questions": results}, indent=2) + "\n"
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
