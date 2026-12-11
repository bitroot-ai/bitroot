"""Agents set up through a JSON file in the user's home (ADR 0038): Cursor, Gemini CLI,
GitHub Copilot, Windsurf and OpenCode, and the hook formats of Gemini and Copilot."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bitroot.interfaces.cli.agents import CURSOR, GEMINI, OPENCODE, WINDSURF
from bitroot.interfaces.cli.hook import (
    COPILOT_HOOK,
    CURSOR_HOOK,
    GEMINI_HOOK,
    hook_output,
    install,
    uninstall,
)

EXE = "/opt/bitroot/bin/bitroot"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("BITROOT_HOME", raising=False)
    monkeypatch.delenv("COPILOT_HOME", raising=False)
    return tmp_path


def test_cursor_entry_is_added_next_to_other_servers_and_kept_on_repeat(home: Path) -> None:
    config = home / ".cursor" / "mcp.json"
    config.parent.mkdir()
    config.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))

    first = CURSOR.connect(home, EXE, assume_yes=True, interactive=False)
    data = json.loads(config.read_text())
    assert first.status == "connected"
    assert data["mcpServers"]["other"] == {"command": "x"}
    assert data["mcpServers"]["bitroot"] == {
        "type": "stdio", "command": EXE, "args": ["mcp", "--all-projects", "--core-tools"],
    }  # fmt: skip
    assert (home / ".cursor" / "mcp.json.bitroot-backup").exists()
    assert CURSOR.connect(home, EXE, True, False).status == "already_connected"


def test_nothing_changes_without_a_yes_or_when_the_agent_is_missing(home: Path) -> None:
    assert CURSOR.connect(home, EXE, False, False).status in ("unavailable", "shown")
    (home / ".cursor").mkdir()
    shown = CURSOR.connect(home, EXE, assume_yes=False, interactive=False)
    assert shown.status == "shown" and not (home / ".cursor" / "mcp.json").exists()
    assert '"bitroot"' in shown.command[1]


def test_a_file_that_is_not_plain_json_is_never_rewritten(home: Path) -> None:
    config = home / ".gemini" / "settings.json"
    config.parent.mkdir()
    config.write_text('{\n  // comments are not JSON\n  "theme": "dark"\n}\n')
    link = GEMINI.connect(home, EXE, assume_yes=True, interactive=False)
    assert link.status == "failed"
    assert "comments" in config.read_text()


def test_opencode_server_goes_directly_under_mcp(home: Path) -> None:
    (home / ".config" / "opencode").mkdir(parents=True)
    assert OPENCODE.connect(home, EXE, True, False).status == "connected"
    data = json.loads((home / ".config" / "opencode" / "opencode.json").read_text())
    assert data["mcp"]["bitroot"] == {
        "type": "local", "command": [EXE, "mcp", "--all-projects"],
    }  # fmt: skip


def test_opencode_entry_from_an_older_bitroot_moves_to_the_documented_place(
    home: Path,
) -> None:
    path = home / ".config" / "opencode" / "opencode.json"
    path.parent.mkdir(parents=True)
    old = {"type": "local", "command": ["old", "mcp"]}
    path.write_text(json.dumps({"mcp": {"servers": {"bitroot": old}, "other": {"x": 1}}}))
    assert OPENCODE.connect(home, EXE, True, False).status == "updated"
    data = json.loads(path.read_text())
    assert "servers" not in data["mcp"] and data["mcp"]["other"] == {"x": 1}
    assert data["mcp"]["bitroot"]["command"][0] == EXE
    assert OPENCODE.connect(home, EXE, True, False).status == "already_connected"


def test_gemini_hook_uses_before_agent_with_a_matcher_and_milliseconds(home: Path) -> None:
    settings = home / ".gemini" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(json.dumps({"theme": "dark"}))
    assert install(EXE, True, False, GEMINI_HOOK).status == "installed"
    data = json.loads(settings.read_text())
    (group,) = data["hooks"]["BeforeAgent"]
    assert group["matcher"] == "*" and group["hooks"][0]["timeout"] == 30000
    assert data["theme"] == "dark"
    assert install(EXE, True, False, GEMINI_HOOK).status == "already_installed"
    assert "Removed" in uninstall(GEMINI_HOOK)
    assert "BeforeAgent" not in json.loads(settings.read_text())["hooks"]


def test_copilot_hook_is_its_own_versioned_file_of_flat_entries(home: Path) -> None:
    assert install(EXE, True, False, COPILOT_HOOK).status == "installed"
    data = json.loads((home / ".copilot" / "hooks" / "bitroot.json").read_text())
    assert data["version"] == 1
    (entry,) = data["hooks"]["userPromptSubmitted"]
    assert entry["command"].endswith("bitroot hook") and entry["timeoutSec"] == 30


def test_upgrading_copilot_moves_the_hook_from_session_start_to_every_prompt(
    home: Path,
) -> None:
    path = home / ".copilot" / "hooks" / "bitroot.json"
    path.parent.mkdir(parents=True)
    old = {"type": "command", "command": f"{EXE} hook", "timeoutSec": 30}
    other = {"type": "command", "command": "other-tool", "timeoutSec": 5}
    path.write_text(json.dumps({"version": 1, "hooks": {"sessionStart": [old, other]}}))
    assert install(EXE, True, False, COPILOT_HOOK).status == "updated"
    hooks = json.loads(path.read_text())["hooks"]
    assert hooks["sessionStart"] == [other]
    assert [e["command"] for e in hooks["userPromptSubmitted"]] == [f"{EXE} hook"]
    assert install(EXE, True, False, COPILOT_HOOK).status == "already_installed"
    assert "Removed" in uninstall(COPILOT_HOOK)
    assert json.loads(path.read_text())["hooks"] == {"sessionStart": [other]}


def test_cursor_hook_runs_before_every_prompt_in_its_hooks_file(home: Path) -> None:
    path = home / ".cursor" / "hooks.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"version": 1, "hooks": {"stop": [{"command": "x"}]}}))
    assert install(EXE, True, False, CURSOR_HOOK).status == "installed"
    data = json.loads(path.read_text())
    assert data["hooks"]["stop"] == [{"command": "x"}]
    assert data["hooks"]["beforeSubmitPrompt"] == [{"command": f"{EXE} hook", "timeout": 30}]
    assert CURSOR.hook is CURSOR_HOOK


def test_the_hook_answers_in_each_agents_format() -> None:
    claude = hook_output({"hook_event_name": "UserPromptSubmit", "prompt": "x"}, "B")
    gemini = hook_output({"hook_event_name": "BeforeAgent", "prompt": "x"}, "B")
    copilot = hook_output({"sessionId": "s", "initialPrompt": "x", "cwd": "/"}, "B")
    copilot_prompt = hook_output({"sessionId": "s", "timestamp": 1, "cwd": "/", "prompt": "x"}, "B")
    cursor = hook_output(
        {"hook_event_name": "beforeSubmitPrompt", "prompt": "x", "workspace_roots": ["/r"]}, "B"
    )
    assert claude["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert gemini["hookSpecificOutput"] == {
        "hookEventName": "BeforeAgent",
        "additionalContext": "B",
    }
    assert copilot == copilot_prompt == {"additionalContext": "B"}
    assert cursor == {"continue": True, "additional_context": "B"}


def test_cursor_events_name_the_project_by_workspace_root() -> None:
    from bitroot.interfaces.cli.hook import _folder

    assert _folder({"workspace_roots": ["/work/app", "/work/lib"]}) == Path("/work/app")
    assert _folder({"cwd": "/here", "workspace_roots": ["/work/app"]}) == Path("/here")


def test_cursor_counts_as_installed_from_its_cli_or_a_fresh_app_bundle(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A fresh install has no ~/.cursor until the app's first launch.
    monkeypatch.setattr("bitroot.interfaces.cli.agents.shutil.which", lambda b: None)
    monkeypatch.setattr("bitroot.interfaces.cli.agents.Path.is_dir",
                        lambda p: str(p).startswith(str(home)) and Path.exists(p))  # fmt: skip
    assert not CURSOR.present()
    (home / "Applications" / "Grok Build.app").mkdir(parents=True)
    assert CURSOR.present()

    brew = "/opt/homebrew/bin/cursor"
    monkeypatch.setattr("bitroot.interfaces.cli.agents.shutil.which",
                        lambda b: brew if b == "cursor" else None)  # fmt: skip
    (home / "Applications" / "Grok Build.app").rmdir()
    assert CURSOR.present()


def test_windsurf_counts_as_installed_from_the_devin_app(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bitroot.interfaces.cli.agents.shutil.which", lambda b: None)
    monkeypatch.setattr("bitroot.interfaces.cli.agents.Path.is_dir",
                        lambda p: str(p).startswith(str(home)) and Path.exists(p))  # fmt: skip
    assert not WINDSURF.present()
    (home / "Applications" / "Devin.app").mkdir(parents=True)
    assert WINDSURF.present()
