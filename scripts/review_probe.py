"""Do reviewers repeat a convention? Year-long probe. Plan: real_eval/REVIEWS_PLAN.md.

Reads pull-request review comments fetched with the GitHub API (one JSON page per file,
``<owner>_<repo>-<page>.json``), keeps normative human top-level comments, splits them by
time, finds lexical candidates for each test comment and asks a blind judge (pinned
Claude Code, Sonnet) whether the test comment is a reusable convention and which
candidates state the same one.

    uv run python scripts/review_probe.py judge --data DIR --repo django_django --out FILE
    uv run python scripts/review_probe.py report FILE...
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

CLAUDE = Path.home() / ".local" / "share" / "claude" / "versions" / "2.1.323"
SPLIT = "2026-09-12"  # first 9 months memory, last 3 months test
START = "2025-12-12"
SAMPLE = 120
CANDIDATES = 8
SEED = 20261212
NORM = re.compile(
    r"\b(please use|should(n't| not)? (be|use)|must|always|never|don't|do not|instead of|"
    r"we (usually|prefer|use|don't)|prefer|avoid|convention|by convention|our)\b",
    re.I,
)
CODE = re.compile(r"```.*?```", re.S)
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_STOP_WORDS = (
    "the a an to of and or in on for is it this that be we should use with as at by "
    "not if can could would there here you from are was but so just do don't does "
    "have has will its than then also maybe like more less only what when which"
)
STOP = frozenset(_STOP_WORDS.split(" "))
SCHEMA = {
    "type": "object",
    "properties": {
        "convention": {"type": "boolean"},
        "repeats": {"type": "array", "items": {"type": "integer"}},
        "why": {"type": "string"},
    },
    "required": ["convention", "repeats", "why"],
}
PROMPT = """You are labelling code-review comments from one software project.

TEST COMMENT (from a later pull request):
<<<
{test}
>>>

EARLIER COMMENTS (from other, earlier pull requests of the same project):
{candidates}

Answer two questions.
1. convention: does the TEST COMMENT state a reusable convention of this project, a way
   things should be done that would apply to other changes too (style, API use, testing,
   docs, naming, structure)? A point only about this change's logic or a bug in it is
   not a convention.
2. repeats: which EARLIER COMMENTS state the same convention as the TEST COMMENT (the
   same rule, possibly in other words)? Give their numbers, or an empty list. Only count
   it if a developer who had read the earlier comment would have known to follow the
   test comment's point. If convention is false, give an empty list.

Reply with JSON only: {{"convention": bool, "repeats": [numbers], "why": "one sentence"}}"""


def load(data: Path, repo: str) -> list[dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for page in sorted(data.glob(f"{repo}-*.json")):
        for c in json.loads(page.read_text()):
            out[c["id"]] = c
    return sorted(out.values(), key=lambda c: c["created_at"])


def keep(c: dict[str, Any]) -> bool:
    user = c.get("user")
    if not user:
        return False  # deleted account
    human = user["type"] != "Bot" and "bot" not in user["login"].lower()
    return (
        human
        and user["login"] != "Copilot"
        and not c.get("in_reply_to_id")
        and c["created_at"] >= START
        and bool(NORM.search(c["body"]))
    )


def words(text: str) -> list[str]:
    return [w.lower() for w in WORD.findall(CODE.sub(" ", text)) if w.lower() not in STOP]


def vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    df = Counter(w for d in docs for w in set(d))
    n = len(docs)
    out = []
    for d in docs:
        tf = Counter(d)
        v = {w: (1 + math.log(k)) * math.log((n + 1) / (df[w] + 1)) for w, k in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out.append({w: x / norm for w, x in v.items()})
    return out


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b.get(w, 0.0) for w, x in a.items())


def clip(text: str, n: int = 700) -> str:
    text = text.strip()
    return text if len(text) <= n else text[:n] + " […]"


def judge_one(test: dict[str, Any], cands: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    order = list(range(len(cands)))
    random.Random(seed).shuffle(order)
    shown = [cands[i] for i in order]
    listed = "\n".join(f"[{k + 1}] <<<\n{clip(c['body'])}\n>>>" for k, c in enumerate(shown))
    prompt = PROMPT.format(test=clip(test["body"], 1500), candidates=listed)
    with tempfile.TemporaryDirectory() as cwd:
        cmd = [str(CLAUDE), "-p", prompt, "--model", "sonnet", "--output-format", "json",
               "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
               "--setting-sources", "", "--no-session-persistence",
               "--json-schema", json.dumps(SCHEMA)]  # fmt: skip
        got = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600,
                             stdin=subprocess.DEVNULL)  # fmt: skip
    try:
        result = json.loads(got.stdout)
        answer = result.get("structured_output") or json.loads(result["result"])
        cost = result.get("total_cost_usd")
    except (ValueError, KeyError, TypeError):
        return {"test_id": test["id"], "error": (got.stdout + got.stderr)[-500:]}
    repeats = [shown[k - 1]["id"] for k in answer.get("repeats", []) if 1 <= k <= len(shown)]
    return {
        "test_id": test["id"], "test_pr": test["pull_request_url"].rsplit("/", 1)[-1],
        "test_at": test["created_at"], "convention": bool(answer.get("convention")),
        "repeat_ids": repeats, "candidate_ids": [c["id"] for c in cands],
        "why": answer.get("why", ""), "cost_usd": cost,
    }  # fmt: skip


def judge(data: Path, repo: str, out: Path) -> None:
    kept = [c for c in load(data, repo) if keep(c)]
    memory = [c for c in kept if c["created_at"] < SPLIT]
    test = [c for c in kept if c["created_at"] >= SPLIT]
    sample = random.Random(f"{SEED}-{repo}").sample(test, min(SAMPLE, len(test)))
    vecs = vectors([words(c["body"]) for c in memory + sample])
    mem_v, test_v = vecs[: len(memory)], vecs[len(memory) :]
    done = set()
    if out.exists():
        rows = [json.loads(line) for line in out.read_text().splitlines() if line]
        rows = [r for r in rows if "error" not in r]  # failed calls are judged again
        out.write_text("".join(json.dumps(r) + "\n" for r in rows))
        done = {r["test_id"] for r in rows}
    jobs = []
    for i, t in enumerate(sample):
        if t["id"] in done:
            continue
        scored = [
            (cosine(test_v[i], mem_v[j]), m)
            for j, m in enumerate(memory)
            if m["pull_request_url"] != t["pull_request_url"]
        ]
        scored.sort(key=lambda x: -x[0])
        jobs.append((t, [m for _, m in scored[:CANDIDATES]], SEED + i))
    print(f"{repo}: kept {len(kept)}, memory {len(memory)}, test {len(test)}, "
          f"sample {len(sample)}, to judge {len(jobs)}", flush=True)  # fmt: skip
    with ThreadPoolExecutor(4) as pool, out.open("a") as f:
        for row in pool.map(lambda job: judge_one(*job), jobs):
            row["repo"] = repo
            f.write(json.dumps(row) + "\n")
            f.flush()


def report(paths: list[Path]) -> None:
    rows = [json.loads(line) for p in paths for line in p.read_text().splitlines() if line]
    for repo in sorted({r["repo"] for r in rows}):
        mine = [r for r in rows if r["repo"] == repo and "error" not in r]
        errors = sum(1 for r in rows if r["repo"] == repo and "error" in r)
        conv = [r for r in mine if r["convention"]]
        rep = [r for r in conv if r["repeat_ids"]]
        share = 100 * len(rep) / len(conv) if conv else 0.0
        cost = sum(r.get("cost_usd") or 0 for r in mine)
        print(f"{repo:16} judged {len(mine)} (errors {errors})  conventions {len(conv)}  "
              f"repeated {len(rep)} ({share:.0f}%)  cost ${cost:.2f}")  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("--data", type=Path, required=True)
    j.add_argument("--repo", required=True)
    j.add_argument("--out", type=Path, required=True)
    r = sub.add_parser("report")
    r.add_argument("paths", type=Path, nargs="+")
    args = parser.parse_args()
    if args.cmd == "judge":
        judge(args.data, args.repo, args.out)
    else:
        report(args.paths)
    sys.exit(0)


if __name__ == "__main__":
    main()
