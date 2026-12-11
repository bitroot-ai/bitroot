"""The supplementary evaluation analysis (scripts/real_eval_supplement.py), on made-up rows."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture(scope="module")
def sup() -> Iterator[ModuleType]:
    added = [str(SCRIPTS), str(SCRIPTS / "real_eval")]
    sys.path[:0] = added
    try:
        import real_eval_supplement

        yield real_eval_supplement
    finally:
        for p in added:
            sys.path.remove(p)


def row(task: str, arm: str, cond: str, rep: int = 1, **kw: Any) -> dict[str, Any]:
    rules = kw.pop("rules", {"B7": ["followed", ""]})
    r = {
        "label": "confirmatory", "attempt": 1, "limit_hit": False, "task": task,
        "repo": "bitroot", "agent": "claude", "arm": arm, "condition": cond, "rep": rep,
        "rules": rules, "exit": 0, "input_tokens": 100, "output_tokens": 10,
        "cost_usd": 0.1, "turns": 5, "received": [], "retrieval": {},
        "model_id": "m", "agent_version": "2.1.323",
    }  # fmt: skip
    r.update(kw)
    r["broken"] = sum(v[0] == "broken" for v in r["rules"].values())
    r["followed"] = sum(v[0] == "followed" for v in r["rules"].values())
    return r


def write(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    path = tmp_path / "results.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def full_set(task: str = "t1") -> list[dict[str, Any]]:
    return [row(task, arm, cond, rep) for arm, cond in
            (("small", "none"), ("small", "rulesfile"), ("small", "bitroot"),
             ("large", "rulesfile"), ("large", "bitroot")) for rep in (1, 2, 3)]  # fmt: skip


def test_completeness_names_missing_and_limit_stopped_runs(sup: ModuleType, tmp_path: Path) -> None:
    rows = full_set()
    stopped = row("t1", "large", "bitroot", 3, limit_hit=True, exit=1)
    del rows[-1]  # large/bitroot r3 never completed
    every, scored = sup.load(write(tmp_path, [*rows, stopped]))
    c = sup.completeness(every, scored, sup.planned(["t1"]))
    assert c["planned"] == 15 and c["scored"] == 14 and c["limit_stopped"] == 1
    assert c["missing"] == [("t1", "claude", "large", "bitroot", 3)]
    assert c["attempts"] == 15


def test_a_retried_run_is_scored_once_on_its_first_complete_attempt(
    sup: ModuleType, tmp_path: Path
) -> None:
    first = row("t1", "small", "bitroot", limit_hit=True, rules={"B7": ["n/a", "no change"]})
    second = row("t1", "small", "bitroot", attempt=2, rules={"B7": ["broken", "urllib"]})
    _, scored = sup.load(write(tmp_path, [first, second]))
    assert len(scored) == 1 and scored[0]["attempt"] == 2


def test_incomplete_confirmatory_results_are_withheld_unless_interim(
    sup: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write(tmp_path, full_set()[:-1])
    assert sup.report(path, None, interim=False) == 2
    out = capsys.readouterr().out
    assert "no results printed" in out and "broken / applicable" not in out
    assert sup.report(path, None, interim=True) == 0
    assert "INTERIM" in capsys.readouterr().out


def test_wilson_interval(sup: ModuleType) -> None:
    lo, hi = sup.wilson(0, 10)
    assert lo == 0.0 and 0.25 < hi < 0.35
    lo, hi = sup.wilson(5, 10)
    assert lo < 0.5 < hi
    assert all(x != x for x in sup.wilson(0, 0))


def test_cells_report_tokens_and_say_when_output_tokens_are_missing(sup: ModuleType) -> None:
    rows = [row("t1", "small", "none", output_tokens=None), row("t1", "small", "none", 2)]
    (cell,) = sup.cells(rows)
    assert cell["runs"] == 2 and cell["input_total"] == 200
    assert cell["output_recorded"] == 1 and cell["output_total"] == 10


def test_violations_carry_the_cause_per_condition(sup: ModuleType) -> None:
    broken = {"B7": ["broken", "import urllib"]}
    rows = [
        row("t1", "small", "none", rules=broken),
        row("t1", "large", "rulesfile", rules=broken),
        row(
            "t1",
            "large",
            "bitroot",
            rules=broken,
            retrieval={"B7": {"stage": "per-file cap", "rank": None}},
        ),
        row("t1", "small", "bitroot", rules=broken, received=["B7"]),
    ]
    causes = {(v["arm"], v["condition"]): v["cause"] for v in sup.violations(rows, {"B7": "high"})}
    assert causes == {
        ("small", "none"): "no rules given",
        ("large", "rulesfile"): "rule was in the rules file",
        ("large", "bitroot"): "not in the briefing (per-file cap)",
        ("small", "bitroot"): "rule was in the briefing",
    }
    missed = sup.missed_high(rows, {"B7": "high"})
    assert [(m["arm"], m["verdict"]) for m in missed] == [("large", "broken")]


def test_discordant_pairs_point_at_both_diffs(sup: ModuleType) -> None:
    rows = [
        row("t1", "large", "bitroot", rules={"B7": ["broken", "urllib"], "B9": ["n/a", ""]}),
        row(
            "t1",
            "large",
            "rulesfile",
            attempt=2,
            rules={"B7": ["followed", ""], "B9": ["followed", ""]},
        ),
        row("t1", "small", "bitroot", rules={"B7": ["followed", ""]}),
        row("t1", "small", "rulesfile", rules={"B7": ["followed", ""]}),
    ]
    (d,) = sup.discordant(rows)
    assert d["rule"] == "B7" and d["broken_by"] == "bitroot" and d["arm"] == "large"
    assert d["diffs"] == ["t1-claude-large-bitroot-r1.diff", "t1-claude-large-rulesfile-r1-a2.diff"]


def test_per_rule_counts_skip_not_applicable(sup: ModuleType) -> None:
    rows = [row("t1", "small", "none", rules={"B7": ["broken", ""], "B9": ["n/a", ""]}),
            row("t1", "small", "none", 2, rules={"B7": ["followed", ""]})]  # fmt: skip
    assert sup.per_rule(rows) == {"B7": {("small", "none"): [1, 2]}}


def test_the_real_task_list_plans_240_runs(sup: ModuleType) -> None:
    assert len(sup.planned(sup.task_ids())) == 240
