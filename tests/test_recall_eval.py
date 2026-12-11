"""The offline recall runner (scripts/recall_eval.py, ADR 0035), on a made-up suite so
the held-out set is not looked at by tests."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture(scope="module")
def recall_eval() -> ModuleType:
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("recall_eval", SCRIPTS / "recall_eval.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BRIEFING = """BitRoot: context for this request.

Team rules that apply. Follow them; [needs review] may be out of date:
- constraint: Charge in cents — Never floats.
- convention: Use the clock [needs review] — Not datetime.now.
- note: Owned by billing

Code to look at first (path:line symbol):
- src/pay.py:1 charge
"""


def test_rule_titles_are_read_from_the_rules_section_only(recall_eval: ModuleType) -> None:
    titles = recall_eval.shown_titles(BRIEFING)
    assert titles == ["Charge in cents", "Use the clock", "Owned by billing"]


def test_scoring_counts_hits_and_false_positives(recall_eval: ModuleType) -> None:
    task = {"expected": ["cents"], "also": ["clock"], "relevant": ["owner"]}
    full = recall_eval.score(task, ["cents", "owner", "other"])
    assert full["hit"] and full["also_shown"] == []
    assert full["applicable_shown"] == 1 and full["applicable"] == 2
    assert full["false_positives"] == ["other"] and full["shown"] == 3
    assert not recall_eval.score(task, ["clock"])["hit"]


def test_a_suite_runs_end_to_end_and_is_recorded_once(
    recall_eval: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = tmp_path / "suite"
    (suite / "fixture" / "pay").mkdir(parents=True)
    (suite / "fixture" / "pay" / "charge.py").write_text(
        "def charge(amount_cents: int) -> int:\n    return amount_cents\n"
    )
    (suite / "fixture" / "pay" / "report.py").write_text("def monthly():\n    return []\n")
    rules = [
        {"id": "cents", "kind": "constraint", "title": "Amounts are integer cents",
         "body": "Never floats for money.", "files": ["pay/charge.py"]},
        {"id": "report", "kind": "note", "title": "Reports run monthly",
         "body": "", "files": ["pay/report.py"]},
    ]  # fmt: skip
    tasks = [
        {"id": "refund", "task": "Add a partial refund to charge.py that takes a percentage.",
         "expected": ["cents"], "also": [], "relevant": []},
    ]  # fmt: skip
    (suite / "rules.json").write_text(json.dumps(rules))
    (suite / "tasks.json").write_text(json.dumps(tasks))
    out = tmp_path / "out.jsonl"
    monkeypatch.chdir(tmp_path)

    (row,) = recall_eval.run(suite, "small", out)
    assert row["hit"] and row["shown_ids"][0] == "cents"
    assert "Amounts are integer cents" in row["briefing"]
    lines = [json.loads(x) for x in out.read_text().splitlines()]
    assert lines[-1]["summary"] and lines[-1]["hits"] == 1 and lines[-1]["rules"] == 2
    with pytest.raises(SystemExit, match="recorded once"):
        recall_eval.run(suite, "small", out)
