"""Squeeze noisy command output (ADR 0081)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.interfaces.cli.app import app
from bitroot.interfaces.squeeze import run, should_wrap, squeeze_text, wrap

runner = CliRunner()


def test_short_output_is_left_alone() -> None:
    raw = "\n".join(f"line {i}" for i in range(20))
    got = squeeze_text(raw)
    assert not got.trimmed and got.text == raw


def test_long_output_keeps_problems_head_and_tail() -> None:
    lines = [f"tests/test_x.py::test_{i} PASSED" for i in range(500)]
    lines[250] = "tests/test_x.py::test_250 FAILED"
    lines[251] = "E   AssertionError: expected 3, got 4"
    lines.append("=== 1 failed, 499 passed in 2.1s ===")
    got = squeeze_text("\n".join(lines))
    assert got.trimmed and got.shown < 80
    assert "test_250 FAILED" in got.text and "AssertionError" in got.text
    assert "1 failed, 499 passed" in got.text and "test_0 PASSED" in got.text
    assert "lines trimmed by BitRoot" in got.text


def test_traceback_is_kept_whole_and_colours_and_repeats_dropped() -> None:
    trace = ["Traceback (most recent call last):"] + [f'  File "a.py", line {i}' for i in range(8)]
    trace += ["ValueError: boom", ""]
    noise = ["\x1b[32mdownloading\x1b[0m 10%\r20%\r100%"] * 3 + ["ok"] * 200
    got = squeeze_text("\n".join(noise + trace + ["ok"] * 100))
    assert "\x1b" not in got.text and "100%" in got.text and "10%" not in got.text
    assert all(line in got.text for line in trace[:-1])
    assert "repeated" in got.text


def test_which_commands_are_wrapped() -> None:
    for yes in ("pytest -q", "uv run pytest tests", "npm test", "pnpm run build",
                "npx tsc --noEmit", "cargo build", "go test ./...", "CI=1 npm ci"):  # fmt: skip
        assert should_wrap(yes), yes
    skip = (
        "ls -la",
        "git status",
        "pytest -q | tail -20",
        "npm test > out.txt",
        "cat <<EOF\nx\nEOF",
        "npm run dev &",
        "echo hi",
        "bitroot squeeze -- pytest",
    )
    for no in skip:
        assert not should_wrap(no), no


def test_run_keeps_exit_code_and_saves_the_full_output(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path)
    script = "import sys\nfor i in range(300): print('ok', i)\nprint('ERROR: bad')\nsys.exit(3)"
    code, text = run([sys.executable, "-c", script], settings)
    assert code == 3
    assert "ERROR: bad" in text and "BitRoot shortened this output" in text
    full = Path(text.rsplit("Full output: ", 1)[1].rstrip("]"))
    assert full.read_text().count("\n") == 301


def test_hook_rewrites_noisy_bash_only_when_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_HOME", str(tmp_path))
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s",
             "tool_input": {"command": "npm test", "description": "Run tests"}}  # fmt: skip
    off = runner.invoke(app, ["hook", "run"], input=json.dumps(event))
    assert off.output.strip() == ""
    monkeypatch.setenv("BITROOT_SQUEEZE", "on")
    on = runner.invoke(app, ["hook", "run"], input=json.dumps(event))
    given = json.loads(on.output)["hookSpecificOutput"]["updatedInput"]
    assert "squeeze -- bash -c 'npm test'" in given["command"]
    assert given["description"] == "Run tests"
    quiet = {**event, "tool_input": {"command": "ls"}}
    assert runner.invoke(app, ["hook", "run"], input=json.dumps(quiet)).output.strip() == ""


def test_wrap_quotes_the_command() -> None:
    assert wrap("pytest -k 'a b'", "/bin/bitroot") == (
        "/bin/bitroot squeeze -- bash -c 'pytest -k '\"'\"'a b'\"'\"''"
    )
