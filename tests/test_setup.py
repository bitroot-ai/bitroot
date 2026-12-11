"""`bitroot setup`: one step from a repository to a connected agent (ADR 0028)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.interfaces.cli.app import app

runner = CliRunner()

FAKE_CLAUDE = """#!/bin/sh
dir="$(dirname "$0")"
echo "$PWD :: $*" >> "$dir/calls.log"
case "$2" in
  get) if [ -f "$dir/added" ]; then cat "$dir/added"; exit 0; fi
       echo "No MCP server found with name: bitroot"; exit 1 ;;
  add) echo "Command: $*" > "$dir/added" ;;
  remove) rm -f "$dir/added" ;;
esac
exit 0
"""


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in `claude` on PATH that records calls, so tests never touch a real one."""
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    exe = bin_dir / "claude"
    exe.write_text(FAKE_CLAUDE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


def calls(bin_dir: Path) -> list[str]:
    log = bin_dir / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


def snapshot(path: Path) -> dict[str, bytes]:
    return {str(p.relative_to(path)): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def test_setup_indexes_imports_and_shows_the_agent_command(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    (repo / "CLAUDE.md").write_text("# Rules\n\n## Never log emails\n\nUse mask_email.\n")
    before = snapshot(repo)
    result = runner.invoke(app, ["setup", str(repo), "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["created"] is True
    assert report["files"] >= 2
    assert report["memories_added"] == 1
    assert report["import_files"] == ["CLAUDE.md"]
    # Not a terminal and no --yes: the command is shown, never run.
    assert report["agent"]["status"] == "shown"
    assert "add" not in " ".join(calls(fake_claude))
    command = report["agent"]["command"]
    assert command[:5] == ["claude", "mcp", "add", "--scope", "local"]
    assert command[-4:] == ["mcp", "-p", str(repo.resolve()), "--core-tools"]
    assert f"BITROOT_HOME={bitroot_home}" in command  # the agent finds the same data
    # The name before -e, which takes several values (Claude Code 2.1.323).
    assert command[5] == "bitroot"
    assert command.index("-e") > 5 and command[command.index("-e") + 2] == "--"
    assert snapshot(repo) == before  # the repository is only read


def test_setup_connects_once_and_is_idempotent(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    first = runner.invoke(app, ["setup", str(repo), "--yes", "--json"])
    assert json.loads(first.output)["agent"]["status"] == "connected"
    adds = [c for c in calls(fake_claude) if ":: mcp add" in c]
    assert len(adds) == 1
    assert adds[0].startswith(str(repo.resolve()))  # local scope: run inside the project

    again = runner.invoke(app, ["setup", str(repo), "--yes", "--json"])
    report = json.loads(again.output)
    assert report["created"] is False
    assert report["agent"]["status"] == "already_connected"
    assert len([c for c in calls(fake_claude) if ":: mcp add" in c]) == 1


def test_setup_replaces_a_server_pointing_elsewhere(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    (fake_claude / "added").write_text("Command: /old/bitroot\nArgs: mcp -p /old/project\n")
    result = runner.invoke(app, ["setup", str(repo), "--yes", "--json"])
    assert json.loads(result.output)["agent"]["status"] == "updated"
    log = calls(fake_claude)
    assert any(":: mcp remove --scope local bitroot" in c for c in log)
    assert any(":: mcp add" in c for c in log)


def test_setup_asks_before_connecting(
    bitroot_home: Path, repo: Path, fake_claude: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bitroot.interfaces.cli.setup._interactive", lambda: True)
    result = runner.invoke(app, ["setup", str(repo)], input="n\nn\n")
    assert result.exit_code == 0, result.output
    assert "Run it?" in result.output
    assert "Claude Code not connected" in result.output
    assert not any(":: mcp add" in c for c in calls(fake_claude))


def test_setup_without_claude_explains(
    bitroot_home: Path, repo: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    result = runner.invoke(app, ["setup", str(repo), "--json"])
    report = json.loads(result.output)
    assert report["agent"]["status"] == "unavailable"
    assert report["files"] >= 1  # the project is still set up


def test_setup_print_shows_settings_for_other_agents(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    result = runner.invoke(app, ["setup", str(repo), "--agent", "print", "--skip-import"])
    assert result.exit_code == 0, result.output
    for name in ("Claude Code:", "Codex:", "Cursor"):
        assert name in result.output
    assert '"mcpServers"' in result.output
    assert "Skipped importing" in result.output
    assert calls(fake_claude) == []


def test_setup_none_only_sets_up_the_project(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    result = runner.invoke(app, ["setup", str(repo), "--agent", "none", "--json"])
    report = json.loads(result.output)
    assert report["agent"] is None
    assert calls(fake_claude) == []


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[str], Path]]:
    """Records the agent launch instead of replacing the test process."""
    seen: list[tuple[list[str], Path]] = []
    monkeypatch.setattr(
        "bitroot.interfaces.cli.setup._launch", lambda cmd, cwd: seen.append((cmd, cwd))
    )
    return seen


def test_claude_sets_up_connects_and_launches(
    bitroot_home: Path,
    repo: Path,
    fake_claude: Path,
    launched: list[tuple[list[str], Path]],
) -> None:
    result = runner.invoke(app, ["claude", "--project", str(repo), "--yes", "--continue"])
    assert result.exit_code == 0, result.output
    assert "Claude Code connected" in result.output
    assert any(":: mcp add" in c for c in calls(fake_claude))
    assert launched == [(["claude", "--continue"], repo.resolve())]

    again = runner.invoke(app, ["claude", "--project", str(repo)])
    assert "Claude Code connected" in again.output  # already connected: no question
    assert len([c for c in calls(fake_claude) if ":: mcp add" in c]) == 1
    assert launched[-1] == (["claude"], repo.resolve())


def test_claude_still_starts_when_connection_is_declined(
    bitroot_home: Path,
    repo: Path,
    fake_claude: Path,
    launched: list[tuple[list[str], Path]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("bitroot.interfaces.cli.setup._interactive", lambda: True)
    result = runner.invoke(app, ["claude", "--project", str(repo)], input="n\nn\n")
    assert result.exit_code == 0, result.output
    assert "Starting Claude Code without BitRoot" in result.output
    assert len(launched) == 1


def test_claude_explains_when_claude_is_missing(
    bitroot_home: Path,
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    launched: list[tuple[list[str], Path]],
) -> None:
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    result = runner.invoke(app, ["claude", "--project", str(repo)])
    assert result.exit_code == 1
    assert launched == []


def test_setup_from_a_subfolder_uses_the_repository_root(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    import subprocess

    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    inner = repo / "src"
    first = json.loads(runner.invoke(app, ["setup", str(inner), "--json"]).output)
    assert first["root"] == str(repo.resolve())  # git root, not the subfolder
    again = json.loads(runner.invoke(app, ["setup", str(inner), "--json"]).output)
    assert again["created"] is False
    assert again["root"] == str(repo.resolve())


def test_every_agent_has_an_adapter_and_printed_settings(tmp_path: Path) -> None:
    from bitroot.interfaces.cli.agents import ADAPTERS
    from bitroot.interfaces.cli.setup import snippets

    assert set(ADAPTERS) == {
        "claude",
        "codex",
        "cursor",
        "gemini",
        "copilot",
        "windsurf",
        "opencode",
    }
    shown = snippets("/bin/bitroot", tmp_path)
    assert shown["Claude Code"].startswith("claude mcp add --scope local")
    # Codex keeps one entry for every folder: no -p, the server serves its cwd.
    assert shown["Codex"] == "codex mcp add bitroot -- /bin/bitroot mcp --core-tools"


FAKE_CODEX = """#!/bin/sh
dir="$(dirname "$0")"
echo "$PWD :: $*" >> "$dir/codex-calls.log"
case "$2" in
  add) shift 3; [ "$1" = "--" ] && shift
       cmd="$1"; shift
       printf '[mcp_servers.bitroot]\\ncommand = "%s"\\nargs = ["%s", "%s"]\\n' "$cmd" "$1" "$2" \\
         > "$CODEX_HOME/config.toml" ;;
  remove) rm -f "$CODEX_HOME/config.toml" ;;
esac
exit 0
"""


@pytest.fixture
def fake_codex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in `codex` that writes config.toml the way `codex mcp add` does."""
    bin_dir = tmp_path / "fake-codex-bin"
    bin_dir.mkdir()
    exe = bin_dir / "codex"
    exe.write_text(FAKE_CODEX)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return bin_dir


def test_setup_connects_codex_and_its_hook(
    bitroot_home: Path,
    repo: Path,
    fake_codex: Path,
    codex_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("BITROOT_HOME", raising=False)  # so the command carries no env
    monkeypatch.setenv("BITROOT_HOME", str(bitroot_home))
    before = snapshot(repo)
    result = runner.invoke(app, ["setup", str(repo), "--agent", "codex", "--yes", "--json"])
    assert result.exit_code == 0, result.output
    report = json.loads(result.output)
    assert report["agent"]["status"] == "connected"
    assert report["agent"]["command"][-2:] == ["mcp", "--core-tools"]  # no -p: every project
    hook = report["hook"]
    assert hook["status"] == "installed" and hook["agent"] == "codex"
    assert "/hooks" in hook["note"]
    hooks = json.loads((codex_home / "hooks.json").read_text())
    (group,) = hooks["hooks"]["UserPromptSubmit"]
    assert group["hooks"][0]["command"].endswith(" hook")
    assert snapshot(repo) == before  # nothing written into the repository


def test_codex_connection_is_idempotent_and_asks_first(
    bitroot_home: Path,
    repo: Path,
    fake_codex: Path,
    codex_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from bitroot.interfaces.cli.agents import ADAPTERS

    monkeypatch.delenv("BITROOT_HOME", raising=False)
    codex = ADAPTERS["codex"]
    assert codex.connect(repo, "/bin/bitroot", False, False).status == "shown"
    assert not (codex_home / "config.toml").exists()  # not asked: nothing changed
    assert codex.connect(repo, "/bin/bitroot", True, False).status == "connected"
    assert codex.connect(repo, "/bin/bitroot", True, False).status == "already_connected"
    moved = codex.connect(repo, "/opt/bitroot", True, False)
    assert moved.status == "updated"
    log = (fake_codex / "codex-calls.log").read_text()
    assert "mcp remove bitroot" in log


def test_codex_is_reported_missing_without_its_command(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.interfaces.cli.agents import ADAPTERS

    monkeypatch.setenv("PATH", "/nonexistent")
    link = ADAPTERS["codex"].connect(repo, "/bin/bitroot", True, False)
    assert link.status == "unavailable" and "codex" in link.detail


def test_setup_ends_with_how_to_see_rules_and_give_feedback(
    bitroot_home: Path, repo: Path, fake_claude: Path
) -> None:
    result = runner.invoke(app, ["setup", str(repo), "--yes", "--json"])
    assert result.exit_code == 0, result.output
    steps = json.loads(result.output)["next_steps"]
    assert steps[0].startswith("Start Claude Code here")
    joined = "\n".join(steps)
    for command in ("bitroot memory list", "bitroot memory add", "bitroot serve --open"):
        assert command in joined
    assert "bitroot feedback" in joined


def test_feedback_prints_where_to_report_and_what_to_include() -> None:
    from bitroot import FEEDBACK_URL, __version__

    result = runner.invoke(app, ["feedback"])
    assert result.exit_code == 0, result.output
    assert FEEDBACK_URL in result.output
    assert f"bitroot {__version__}" in result.output


def test_setup_shows_the_closing_lines_when_it_only_prints_settings(
    bitroot_home: Path, repo: Path
) -> None:
    result = runner.invoke(app, ["setup", str(repo), "--agent", "print", "--json"])
    assert result.exit_code == 0, result.output
    steps = "\n".join(json.loads(result.output)["next_steps"])
    assert "bitroot memory list" in steps and "bitroot feedback" in steps


def test_a_long_list_of_imported_files_is_cut_to_a_count() -> None:
    from bitroot.interfaces.cli.setup import _some

    assert _some(["a", "b"]) == "a, b"
    assert _some(["a", "b", "c", "d"]) == "a, b, c, d"
    assert _some([f"f{i}" for i in range(56)]) == "f0, f1, f2 and 53 more"
