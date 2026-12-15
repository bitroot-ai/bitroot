"""Spend fewer tokens reading (ADR 0080): read_symbol and the repeat-read guard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.interfaces.cli.app import app
from bitroot.interfaces.savings import symbol_source

runner = CliRunner()
SOURCE = (
    "class Shop:\n    def total(self, items):\n        return sum(items)\n\n\n"
    "def helper():\n    return 1\n"
)


def test_symbol_source_reads_one_symbol_as_on_disk(tmp_path: Path) -> None:
    path = tmp_path / "shop.py"
    path.write_text(SOURCE)
    [found] = symbol_source(path, "Shop.total")
    assert found["lines"] == "2-3"
    assert "return sum(items)" in found["source"]
    assert "helper" not in found["source"]
    assert symbol_source(path, "missing") == []


def run_hook(event: dict[str, object]) -> str:
    result = runner.invoke(app, ["hook", "run"], input=json.dumps(event))
    assert result.exit_code == 0, result.output
    return result.output.strip()


def test_repeat_read_of_unchanged_file_is_refused_once(
    tmp_path: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "shop.py"
    path.write_text(SOURCE)
    read = {"session_id": "r1", "tool_name": "Read", "tool_input": {"file_path": str(path)}}
    pre = {**read, "hook_event_name": "PreToolUse"}
    post = {**read, "hook_event_name": "PostToolUse"}
    run_hook(post)
    assert run_hook(pre) == ""  # off unless BITROOT_SAVE=on
    monkeypatch.setenv("BITROOT_SAVE", "on")
    assert run_hook(pre) == ""  # nothing recorded yet while off: first read goes through
    run_hook(post)
    refused = json.loads(run_hook(pre))["hookSpecificOutput"]
    assert refused["permissionDecision"] == "deny"
    assert "shop.py" in refused["permissionDecisionReason"]
    assert run_hook(pre) == ""  # the agent insisted: let it through
    path.write_text(SOURCE + "# changed\n")
    run_hook(post)
    path.write_text(SOURCE + "# changed again\n")
    assert run_hook(pre) == ""  # changed since it was read


def test_tool_hooks_install_only_on_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    result = runner.invoke(app, ["hook", "install", "--tools"])
    assert result.exit_code == 0, result.output
    hooks = json.loads((tmp_path / "settings.json").read_text())["hooks"]
    assert hooks["PreToolUse"][0]["matcher"] == "Read|Bash|Edit|Write|MultiEdit"
    assert "Bash" in hooks["PostToolUse"][0]["matcher"]
    runner.invoke(app, ["hook", "uninstall"])
    left = json.loads((tmp_path / "settings.json").read_text()).get("hooks", {})
    assert "PreToolUse" not in left and "PostToolUse" not in left


def test_read_symbol_tool_only_when_saving(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from bitroot.config import Settings
    from bitroot.interfaces.mcp.server import build_server

    def names() -> set[str]:
        server = build_server(settings=Settings(home=tmp_path), core_tools=True)
        return {t.name for t in server._tool_manager.list_tools()}

    assert "read_symbol" not in names()
    monkeypatch.setenv("BITROOT_SAVE", "on")
    assert "read_symbol" in names()
