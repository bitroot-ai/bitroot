"""Capture Part B: lessons a session learned by failing (ADR 0079)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.interfaces.cli.app import app
from bitroot.interfaces.notice import core_command, find_lessons, segments, tool_of

runner = CliRunner()


def cmd(text: str, failed: bool = False, err: str = "") -> dict[str, object]:
    return {"cmd": text, "failed": failed, "err": err}


def test_commands_are_read_past_plumbing_and_chains() -> None:
    assert segments("ls x; npx tsc -p . 2>&1 | tail -5") == ["ls x", "npx tsc -p ."]
    assert core_command("grep test package.json; npm test 2>&1 | tail -3") == "npm test"
    assert tool_of("NODE_ENV=test uv run pytest -q") == "pytest"
    assert core_command("npm test 2>&1 | head; ls out; node --version") == "npm test"


def test_another_form_and_setup_first() -> None:
    rows = [
        cmd("pytest -q", True, "zsh: command not found: pytest"),
        cmd("uv run pytest -q 2>&1 | tail -3"),
    ]
    [lesson] = find_lessons(rows)
    assert lesson.title == "Use `uv run pytest -q` instead of `pytest -q`"
    assert "command not found" in lesson.body
    rows = [
        cmd("npx tsc --noEmit 2>&1 | tail", True, "error TS2307: Cannot find module 'react'"),
        cmd("npm ci 2>&1 | tail -2"),
        cmd("npx tsc --noEmit 2>&1 | tail"),
    ]
    assert [x.title for x in find_lessons(rows)] == ["Run `npm ci` before `npx tsc --noEmit`"]


def test_no_lesson_from_reruns_code_fixes_or_giving_up() -> None:
    flaky = [cmd("pytest", True, "Traceback (most recent call last)"), cmd("pytest")]
    assert find_lessons(flaky) == []
    fixed_code = [
        cmd("uv run pytest", True, "Traceback (most recent call last)"),
        {"edit": "src/app.py"},
        cmd("uv run pytest"),
    ]
    assert find_lessons(fixed_code) == []
    gave_up = [cmd("npx tsc", True, "error TS2307"), cmd("ls node_modules")]
    assert find_lessons(gave_up) == []


def test_hook_records_commands_and_files_lessons_at_stop(
    core: Core, repo: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo)
    (repo / "pyproject.toml").write_text("[project]\nname='x'\n")
    base = {"cwd": str(repo), "session_id": "n1"}

    def send(event: dict[str, object]) -> None:
        result = runner.invoke(app, ["hook", "run"], input=json.dumps({**base, **event}))
        assert result.exit_code == 0, result.output

    def bash(command: str, out: str) -> None:
        send({"hook_event_name": "PostToolUse", "tool_name": "Bash",
              "tool_input": {"command": command}, "tool_response": {"stdout": out}})  # fmt: skip

    monkeypatch.setenv("BITROOT_CAPTURE", "listen")
    bash("pytest -q", "zsh: command not found: pytest")
    assert not list((bitroot_home / "hook-sessions").glob("*.cmds"))  # opt-in until measured
    monkeypatch.setenv("BITROOT_CAPTURE", "notice")
    bash("pytest -q", "zsh: command not found: pytest")
    bash("uv run pytest -q 2>&1 | tail -2", "2 passed")
    send({"hook_event_name": "Stop", "stop_hook_active": False})
    send({"hook_event_name": "Stop", "stop_hook_active": False})  # not filed twice
    with Core.open(Settings(home=bitroot_home)) as fresh:
        found = fresh.memory_review.list_suggestions(repo)
    assert [s.title for s in found] == ["Use `uv run pytest -q` instead of `pytest -q`"]
    assert [e.ref for e in found[0].evidence] == ["pyproject.toml"]


def test_struggled_needs_a_failure_then_the_same_tool_working() -> None:
    from bitroot.interfaces.notice import struggled

    assert not struggled([{"cmd": "uv run pytest", "failed": False}])
    assert not struggled([{"cmd": "uv run pytest", "failed": True}])
    assert struggled([
        {"cmd": "uv run pytest -q", "failed": True},
        {"edit": "src/app.py"},
        {"cmd": "uv run pytest -q tests/test_app.py", "failed": False},
    ])  # fmt: skip
    # a fix chained after a setup command still counts
    assert struggled([
        {"cmd": "npm test", "failed": True},
        {"cmd": "node scripts/build-schema.js && npm test", "failed": False},
    ])  # fmt: skip
    # an inspection command working later is not the same tool getting fixed
    assert not struggled([{"cmd": "npx tsc", "failed": True}, {"cmd": "ls src", "failed": False}])
