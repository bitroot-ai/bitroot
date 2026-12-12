"""The full real-repository evaluation's runner pieces (scripts/real_eval_full.py and
scripts/real_eval/diagnose.py) that do not need an agent."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture(scope="module")
def full() -> Iterator[ModuleType]:
    added = [str(SCRIPTS), str(SCRIPTS / "real_eval")]
    sys.path[:0] = added
    try:
        import real_eval_full

        yield real_eval_full
    finally:
        for p in added:
            sys.path.remove(p)


def test_rules_and_tasks_are_consistent(full: ModuleType) -> None:
    rules = full.load_rules()
    assert set(rules["small"]) == {"plane", "bitroot"}
    tasks = json.loads((full.SUITE / "tasks_full.json").read_text())
    assert len(tasks) == 16
    for task in tasks:
        ids = {r["id"] for r in rules["small"][task["repo"]]}
        assert set(task["checks"]) <= ids, task["id"]
        assert all(c in full.CHECKS for c in task["checks"])
        assert isinstance(task["categories"], list) and task["categories"]
        assert task["expected_changes"] and task["suitable_for_all_conditions"] is True
    for repo in rules["small"]:
        assert all(r.get("severity") in ("high", "medium", "low") for r in rules["small"][repo])
        assert len(rules["large"][repo]) > 250
    assert set(full.PILOT_TASKS) <= {t["id"] for t in tasks}


def test_transcript_facts_and_received_briefing(full: ModuleType, tmp_path: Path) -> None:
    from diagnose import received_titles

    briefing = (
        "BitRoot briefing for this request.\n\nTeam rules that apply. Follow them:\n"
        "- constraint: Never call the network — BitRoot runs offline.\n"
        "- convention: Store times in UTC [needs review] — Use utc_now().\n"
    )
    hook = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "additionalContext": briefing}}  # fmt: skip
    events = [
        {"type": "system", "subtype": "hook_response", "output": json.dumps(hook)},
        {"type": "system", "subtype": "init", "model": "m-1", "claude_code_version": "9.9"},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read"}, {"type": "text", "text": "x"},
            {"type": "tool_use", "name": "Read"}, {"type": "tool_use", "name": "Edit"}]}},
        "not json",
    ]  # fmt: skip
    log = tmp_path / "run.jsonl"
    log.write_text("\n".join(e if isinstance(e, str) else json.dumps(e) for e in events))
    facts = full.transcript_facts(log, "claude")
    assert facts == {"model_id": "m-1", "agent_version": "9.9",
                     "tool_calls": {"Read": 2, "Edit": 1}}  # fmt: skip
    titles, size = received_titles(log)
    assert titles == ["Never call the network", "Store times in UTC"]
    assert size == len(briefing)


def test_diagnose_names_the_stage_that_drops_a_rule(full: ModuleType, tmp_path: Path) -> None:
    from diagnose import diagnose

    tree = tmp_path / "repo"
    (tree / "pkg").mkdir(parents=True)
    (tree / "pkg" / "invoices.py").write_text(
        "def render_invoice(total):\n    return f'Invoice {total}'\n"
    )
    (tree / "pkg" / "other.py").write_text("def unrelated():\n    return 1\n")
    rules = [
        {"id": "R1", "kind": "convention", "title": "Invoice totals are shown in cents",
         "body": "Render invoice totals as integer cents.", "files": ["pkg/invoices.py"]},
        {"id": "R2", "kind": "convention", "title": "Queue workers retry three times",
         "body": "Background queues retry jobs three times.", "files": ["pkg/other.py"]},
    ] + [
        {"id": f"X{i}", "kind": "note", "title": f"Invoice rendering rule number {i}",
         "body": "Invoice rendering detail.", "files": ["pkg/invoices.py"]}
        for i in range(6)
    ]  # fmt: skip
    home = tmp_path / "home"
    full.pilot.setup_bitroot(home, tree, rules)
    found = diagnose(home, tree, "Change how render_invoice shows the invoice total",
                     {r["id"]: r["title"] for r in rules}, set())  # fmt: skip
    assert found["R2"]["stage"] == "not a candidate"
    stages = {found[r["id"]]["stage"] for r in rules if r["id"] != "R2"}
    assert "in briefing" in stages
    assert "per-file cap" in stages  # seven rules on one file, three allowed
    assert found["_meta"]["per_file"] == 3


def test_a_task_subset_is_never_confirmatory(
    full: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(full, "pin_claude", lambda work: None)  # not installed in CI
    out = tmp_path / "out.jsonl"
    out.write_text(json.dumps({"label": "exploratory"}) + "\n")
    with pytest.raises(SystemExit, match="exploratory"):
        full.run(tmp_path, out, ("claude",), 1, None, "confirmatory")


def test_usage_limit_runs_are_retried_and_not_scored(full: ModuleType, tmp_path: Path) -> None:
    limit = {"type": "result", "is_error": True, "api_error_status": 429,
             "result": "You've hit your 5-hour limit · resets 3:20pm"}  # fmt: skip
    other = {"type": "result", "is_error": True, "api_error_status": 500, "result": "boom"}
    (tmp_path / "t-claude-small-none-r1.jsonl").write_text(json.dumps(limit))
    (tmp_path / "t-claude-small-bitroot-r1.jsonl").write_text(json.dumps(other))
    assert full.limit_text(tmp_path / "t-claude-small-none-r1.jsonl")
    assert not full.limit_text(tmp_path / "t-claude-small-bitroot-r1.jsonl")

    def row(cond: str, **extra: object) -> dict[str, object]:
        return {"task": "t", "agent": "claude", "arm": "small", "condition": cond, "rep": 1,
                "exit": 1, **extra}  # fmt: skip

    old = row("none")  # written before limit_hit existed: judged from its transcript
    assert full.stopped_by_limit(old, tmp_path)
    failed = row("bitroot")  # a real failure is kept and scored, never retried
    assert not full.stopped_by_limit(failed, tmp_path)
    retry = row("none", limit_hit=False, attempt=2)
    again = row("none", limit_hit=False, attempt=3)
    kept = full.scored([old | {"limit_hit": True}, failed | {"limit_hit": False}, retry, again])
    assert kept == [failed | {"limit_hit": False}, retry]
