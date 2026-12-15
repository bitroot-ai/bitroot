"""Session handover (ADR 0093): notes from one session briefed to the next."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.interfaces import handover
from bitroot.interfaces.cli.app import app

runner = CliRunner()
PROMPT = "change the greeting printed by main"
REPLY = (
    "Done.\n"
    "HANDOVER: decided — greeting text moves to config.toml — src/main.py\n"
    "HANDOVER: tried — reading it from env failed, tests set no env — -\n"
    "HANDOVER: open — the CLI flag --greeting is not wired yet — src/cli.py\n"
    "HANDOVER: bogus — not a kind — x\n"
)


@pytest.fixture
def project(core: Core, repo: Path) -> Path:
    (repo / "src" / "main.py").write_text("def print_greeting():\n    print('hi')\n")
    core.projects.init_project(repo)
    core.index.index_project(repo)
    return repo


@pytest.fixture
def env(bitroot_home: Path) -> dict[str, str]:
    return {"BITROOT_HOME": str(bitroot_home), "BITROOT_HANDOVER": "on"}


def hook(event: dict[str, object], env: dict[str, str]) -> str:
    result = runner.invoke(app, ["hook"], input=json.dumps(event), env=env)
    assert result.exit_code == 0, result.output
    return result.output.strip()


def prompt(repo: Path, session: str) -> dict[str, object]:
    return {"hook_event_name": "UserPromptSubmit", "prompt": PROMPT, "cwd": str(repo),
            "session_id": session}  # fmt: skip


def tool(repo: Path, session: str, name: str, **given: object) -> dict[str, object]:
    return {"hook_event_name": "PostToolUse", "tool_name": name, "cwd": str(repo),
            "session_id": session, "tool_input": given, "tool_response": {}}  # fmt: skip


def stop(repo: Path, session: str, active: bool, message: str = "") -> dict[str, object]:
    return {"hook_event_name": "Stop", "cwd": str(repo), "session_id": session,
            "stop_hook_active": active, "last_assistant_message": message}  # fmt: skip


def test_parse_keeps_known_kinds_and_drops_the_rest() -> None:
    got = handover.parse(REPLY + "HANDOVER: none\n")
    assert [g["kind"] for g in got] == ["decided", "tried", "open"]
    assert got[0] == {"kind": "decided", "text": "greeting text moves to config.toml",
                      "file": "src/main.py"}  # fmt: skip
    assert got[1]["file"] == ""
    assert handover.parse("HANDOVER: none") == []
    secret = "HANDOVER: note — key is AKIAABCDEFGHIJKLMNOP — -"
    assert handover.parse(secret) == []


def test_a_session_hands_over_to_the_next(project: Path, env: dict[str, str]) -> None:
    assert "BitRoot briefing" in hook(prompt(project, "s1"), env)
    hook(tool(project, "s1", "Read", file_path=str(project / "src" / "main.py")), env)
    hook(tool(project, "s1", "Edit", file_path=str(project / "src" / "main.py")), env)
    asked = json.loads(hook(stop(project, "s1", active=False), env))
    assert asked["decision"] == "block" and "HANDOVER:" in asked["reason"]
    assert hook(stop(project, "s1", active=True, message=REPLY), env) == ""
    assert hook(stop(project, "s1", active=False), env) == ""  # asked once only

    brief = json.loads(hook(prompt(project, "s2"), env))["hookSpecificOutput"]
    text = brief["additionalContext"]
    assert "From the last session on this branch (unverified notes" in text
    assert text.index("open: the CLI flag") < text.index("tried: reading it from env")
    assert text.index("tried:") < text.index("decided:")
    assert "src/main.py (edited)" in text
    assert len(text.split("From the last session")[1]) <= handover.MAX_CHARS


def test_off_by_default_and_quiet_without_work(
    project: Path, env: dict[str, str], bitroot_home: Path
) -> None:
    off = {"BITROOT_HOME": str(bitroot_home)}
    hook(tool(project, "s1", "Edit", file_path=str(project / "src" / "main.py")), off)
    assert hook(stop(project, "s1", active=False), off) == ""
    assert hook(stop(project, "s2", active=False), env) == ""  # no edits, few calls


def test_handovers_expire_and_are_capped(project: Path, bitroot_home: Path) -> None:
    settings = Settings(home=bitroot_home)
    for n in range(7):
        entry = {"at": 1000.0 + n, "lines": [{"kind": "note", "text": f"n{n}", "file": ""}]}
        handover._store(settings, project, "main", entry)
    assert handover.load(settings, project, "main") == []  # all older than 14 days
    import time

    for n in range(7):
        entry = {"at": time.time() + n, "lines": [{"kind": "note", "text": f"n{n}", "file": ""}]}
        handover._store(settings, project, "main", entry)
    kept = handover.load(settings, project, "main")
    assert [e["lines"][0]["text"] for e in kept] == ["n6", "n5", "n4", "n3", "n2"]


def test_list_and_clear(project: Path, env: dict[str, str]) -> None:
    hook(tool(project, "s1", "Edit", file_path=str(project / "src" / "main.py")), env)
    hook(stop(project, "s1", active=False), env)
    hook(stop(project, "s1", active=True, message=REPLY), env)
    listed = runner.invoke(app, ["handover", "list", "--project", str(project)], env=env)
    assert "greeting text moves to config.toml" in listed.output
    cleared = runner.invoke(app, ["handover", "clear", "--project", str(project)], env=env)
    assert "Removed 1 handover" in cleared.output
    again = runner.invoke(app, ["handover", "list", "--project", str(project)], env=env)
    assert "No handovers" in again.output
