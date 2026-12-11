"""Probe: does task-rule embedding similarity improve the briefing's rule ranking?
(ADR 0046)

Development sets only (the six recall sets, all already used for tuning), scale
variant. Nothing here is part of Bitroot: the ranking is patched in this process, and
the model runs only in this script.

    # 1. similarity of every task to every rule (downloads BAAI/bge-small-en-v1.5, ~67 MB)
    FASTEMBED_CACHE_PATH=~/.cache/bitroot-embed uv run --with fastembed \\
        python scripts/embedding_probe.py sims --out ~/.cache/bitroot-eval/embed-sims.json
    # 2. the ranking with similarity added in each recorded way
    uv run --with numpy python scripts/embedding_probe.py grid \\
        --sims ~/.cache/bitroot-eval/embed-sims.json \\
        --out docs/benchmarks/embedding-probe-adr0046.jsonl

Similarity is a z-score over all rules of the project for that task. Ways it is used
(`Variant`):

- ``add``: score += add * max(0, z - 1), a boost for rules that mean much the same.
- ``extra``: the ``extra`` rules most similar to the task become candidates too.
- ``mult``: score * max(0.15, 1 + mult * clip(z, -2, 3) / 2), a penalty as well.
- ``rrf``: reciprocal-rank fusion of the ranking with the similarity order.
- ``proc``: rules about changes in general ordered by similarity instead of text, and
  ``proc_min`` leaves out those with z below it.
"""

from __future__ import annotations

import argparse
import dataclasses
import inspect
import json
import sys
import tempfile
import textwrap
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import recall_eval  # noqa: E402
from agent_bench import PROMPT  # noqa: E402

SETS = [f"recall_holdout{n}" for n in ("", "2", "3", "4", "5", "6")]
MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@dataclasses.dataclass(frozen=True)
class Variant:
    add: float = 0.0
    extra: int = 0
    mult: float = 0.0
    rrf: float = 0.0
    rrf_weight: float = 1.0
    proc: str = "text"
    proc_min: float = -9.0


GRID = [
    Variant(),
    *(Variant(add=w) for w in (0.3, 0.6, 1.0)),
    Variant(add=0.6, extra=10),
    Variant(add=0.6, extra=20),
    Variant(add=1.0, extra=20),
    Variant(proc="sim"),
    Variant(proc_min=0.0),
    Variant(proc="sim", proc_min=0.0),
    Variant(add=0.6, extra=10, proc="sim", proc_min=0.0),
    Variant(add=0.6, extra=20, proc="sim", proc_min=0.5),
    Variant(add=1.0, extra=20, proc="sim", proc_min=0.0),
    *(Variant(mult=m) for m in (0.2, 0.4, 0.6, 0.8)),
    *(Variant(rrf=k, rrf_weight=w) for k in (10.0, 60.0) for w in (0.5, 1.0)),
]


# -- similarity -------------------------------------------------------------------------


def _suite(name: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    suite = ROOT / "scripts" / name
    rules = json.loads((suite / "rules.json").read_text()) + recall_eval._load_scale(suite).rules()
    return rules, json.loads((suite / "tasks.json").read_text())


def sims(out: Path) -> None:
    import numpy as np
    from fastembed import TextEmbedding

    model = TextEmbedding(MODEL)
    table: dict[str, dict[str, float]] = {}
    for name in SETS:
        rules, tasks = _suite(name)
        rv = np.array(list(model.embed([f"{r['title']}. {r['body']}" for r in rules])))
        tv = np.array(list(model.embed([QUERY_PREFIX + t["task"] for t in tasks])))
        for task, row in zip(tasks, tv @ rv.T, strict=True):
            table[f"{name}|{task['id']}"] = {
                r["id"]: float(v) for r, v in zip(rules, row, strict=True)
            }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table))
    print(f"wrote {len(table)} tasks to {out}")
    separation(table)


def separation(table: dict[str, dict[str, float]]) -> None:
    """How well similarity alone tells applicable rules from the rest: the chance an
    applicable rule is more similar than an inapplicable one (AUC, mean over tasks),
    and where each task's target rule ranks among all rules by similarity."""
    aucs: list[float] = []
    ranks = {"top 8": 0, "9-20": 0, "21-50": 0, "below 50": 0}
    for name in SETS:
        _, tasks = _suite(name)
        for task in tasks:
            sim = table[f"{name}|{task['id']}"]
            applicable = set(task["expected"]) | set(task.get("also", []))
            others = [
                v for k, v in sim.items() if k not in applicable | set(task.get("relevant", []))
            ]
            pairs = [p > n for k, p in sim.items() if k in applicable for n in others]
            aucs.append(sum(pairs) / len(pairs))
            order = sorted(sim, key=lambda k: -sim[k])
            for rid in task["expected"]:
                pos = order.index(rid)
                key = (
                    "top 8"
                    if pos < 8
                    else "9-20"
                    if pos < 20
                    else "21-50"
                    if pos < 50
                    else "below 50"
                )
                ranks[key] += 1
    print(f"mean AUC {sum(aucs) / len(aucs):.3f}; target rule by similarity alone: {ranks}")


# -- the patched ranking ------------------------------------------------------------------

_CURRENT: dict[str, Any] = {"ids": {}, "z": {}, "v": Variant()}


def _z(title: str) -> float:
    return float(_CURRENT["z"].get(_CURRENT["ids"].get(title), 0.0))


def _patch(source: str, old: str, new: str) -> str:
    if old not in source:
        raise SystemExit(f"the ranking changed; this probe no longer applies:\n{old}")
    return source.replace(old, new, 1)


def _install() -> None:
    from bitroot.services import search as search_mod

    cls = search_mod.SearchService
    src = textwrap.dedent(inspect.getsource(cls._briefing_memories))
    text_line = "    text = self._text_scores(query, matched, set(anchored))\n"
    src = _patch(
        src,
        text_line,
        text_line
        + (
            "    if V().extra:\n"
            "        every = self._memories.query(project.id, MemoryFilter())\n"
            "        for m in sorted(every, key=lambda m: -Z(m.title))[: V().extra]:\n"
            "            found.setdefault(m.id, m)\n"
        ),
    )
    score_line = (
        "        score = by_text"
        " + (ANCHOR_WEIGHT if by_text > 0 else ANCHOR_ONLY_WEIGHT) * weight\n"
    )
    src = _patch(
        src,
        score_line,
        score_line
        + (
            "        z = Z(memory.title)\n"
            "        score += V().add * max(0.0, z - 1.0)\n"
            "        if V().mult:\n"
            "            score *= max(0.15, 1 + V().mult * min(max(z, -2.0), 3.0) / 2)\n"
        ),
    )
    sort_line = "    scored.sort(key=lambda item: (-item[0], -item[1], item[2]))\n"
    src = _patch(
        src,
        sort_line,
        sort_line
        + (
            "    if V().rrf:\n"
            "        k, w = V().rrf, V().rrf_weight\n"
            "        by_sim = sorted(\n"
            "            range(len(scored)), key=lambda i: -Z(scored[i][3].memory.title)\n"
            "        )\n"
            "        srank = {i: r for r, i in enumerate(by_sim)}\n"
            "        fused = {i: 1 / (k + i) + w / (k + srank[i]) for i in range(len(scored))}\n"
            "        order = sorted(fused, key=lambda i: -fused[i])\n"
            "        scored = [scored[i] for i in order]\n"
        ),
    )
    psrc = textwrap.dedent(inspect.getsource(cls._process_rules))
    psrc = _patch(
        psrc,
        "        if rank is not None:\n"
        "            pool.append((-text.get(memory.id, 0.0), rank, memory.title, memory))\n",
        "        if rank is not None and Z(memory.title) >= V().proc_min:\n"
        "            key = -Z(memory.title) if V().proc == 'sim' else -text.get(memory.id, 0.0)\n"
        "            pool.append((key, rank, memory.title, memory))\n",
    )
    for name, code in (("_briefing_memories", src), ("_process_rules", psrc)):
        namespace = dict(vars(search_mod)) | {"Z": _z, "V": lambda: _CURRENT["v"]}
        exec(compile(code, f"embedding_probe:{name}", "exec"), namespace)
        setattr(cls, name, namespace[name])


def _run_set(name: str, table: dict[str, dict[str, float]], variants: list[Variant]) -> list[dict]:
    from bitroot.config import Settings
    from bitroot.interfaces.cli.hook import briefing_for

    rules, tasks = _suite(name)
    ids = {r["title"]: r["id"] for r in rules}
    high = {r["id"] for r in rules if "severity:high" in r.get("tags", [])}
    process = {r["id"] for r in rules if r["id"].startswith("p-")}
    rows = []
    with tempfile.TemporaryDirectory(prefix="bitroot-embed-") as tmp:
        work = Path(tmp)
        tree = recall_eval._prepare(ROOT / "scripts" / name, "scale", work, rules)
        settings = Settings(home=work / "home")
        for variant in variants:
            for task in tasks:
                raw = table[f"{name}|{task['id']}"]
                mean = sum(raw.values()) / len(raw)
                sd = (sum((v - mean) ** 2 for v in raw.values()) / len(raw)) ** 0.5 or 1.0
                _CURRENT.update(ids=ids, v=variant, z={k: (v - mean) / sd for k, v in raw.items()})
                event = {
                    "prompt": PROMPT.format(task=task["task"]),
                    "cwd": str(tree),
                    "session_id": "",
                }
                text = briefing_for(event, settings) or ""
                shown = [ids.get(t, f"?{t}") for t in recall_eval.shown_titles(text)]
                applicable = set(task["expected"]) | set(task.get("also", []))
                rows.append(
                    {
                        "variant": dataclasses.asdict(variant),
                        "suite": name,
                        "task": task["id"],
                        **recall_eval.score(task, shown),
                        "shown_ids": shown,
                        "high_shown": len(applicable & high & set(shown)),
                        "high": len(applicable & high),
                        "process_shown": len(applicable & process & set(shown)),
                        "process": len(applicable & process),
                        "briefing_chars": len(text),
                    }
                )
    return rows


def grid(sims_path: Path, out: Path) -> None:
    if out.exists():
        sys.exit(f"{out} exists; write to a new file.")
    table = json.loads(sims_path.read_text())
    _install()
    rows = [row for name in SETS for row in _run_set(name, table, GRID)]
    summaries = []
    for variant in GRID:
        mine = [r for r in rows if r["variant"] == dataclasses.asdict(variant)]
        s = {
            "summary": True,
            "variant": dataclasses.asdict(variant),
            "tasks": len(mine),
            "hits": sum(r["hit"] for r in mine),
            "applicable_shown": sum(r["applicable_shown"] for r in mine),
            "applicable": sum(r["applicable"] for r in mine),
            "false_positives": sum(len(r["false_positives"]) for r in mine),
            "rules_shown": sum(r["shown"] for r in mine),
            "high_shown": sum(r["high_shown"] for r in mine),
            "high": sum(r["high"] for r in mine),
            "process_shown": sum(r["process_shown"] for r in mine),
            "process": sum(r["process"] for r in mine),
            "missed": [f"{r['suite']}/{r['task']}" for r in mine if not r["hit"]],
        }
        summaries.append(s)
        v = ", ".join(
            f"{k}={val}" for k, val in s["variant"].items() if val != getattr(Variant(), k)
        )
        print(
            f"{v or 'baseline':42} target {s['hits']}/{s['tasks']}  applicable "
            f"{s['applicable_shown']}/{s['applicable']}  false positives "
            f"{s['false_positives']}/{s['rules_shown']}  high {s['high_shown']}/{s['high']}  "
            f"process {s['process_shown']}/{s['process']}"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in [*rows, *summaries]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sims", help="embed every task and rule of the development sets")
    s.add_argument("--out", type=Path, required=True)
    g = sub.add_parser("grid", help="score every variant on every development set")
    g.add_argument("--sims", type=Path, required=True)
    g.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.cmd == "sims":
        sims(args.out.expanduser())
    else:
        grid(args.sims.expanduser(), args.out.expanduser())


if __name__ == "__main__":
    main()
