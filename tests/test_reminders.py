"""Edit-time reminders of briefed rules (ADR 0092)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.memory import Memory, MemoryKind, Provenance, SourceType
from bitroot.interfaces import reminders
from bitroot.interfaces.cli.app import app
from bitroot.interfaces.cli.hook import briefing_for
from bitroot.services.memory import AnchorSpec, NewMemory

runner = CliRunner()
PROMPT = "change the greeting printed by main"


@pytest.fixture
def project(core: Core, repo: Path) -> Path:
    (repo / "src" / "main.py").write_text("def print_greeting():\n    print('hi')\n")
    (repo / "web").mkdir()
    (repo / "web" / "greeting.ts").write_text("export const greeting = 'hi'\n")
    core.projects.init_project(repo)
    core.index.index_project(repo)
    human = Provenance(SourceType.HUMAN, "team")
    core.memory.add(repo, NewMemory(
        kind=MemoryKind.CONSTRAINT, title="Greeting printed by main comes from the config",
        body="Never hard-code the greeting text.", provenance=human,
        anchors=[AnchorSpec(repo / "src" / "main.py")]))  # fmt: skip
    core.memory.add(repo, NewMemory(
        kind=MemoryKind.CONVENTION, title="Greeting widgets use the shared greeting button",
        body="Do not hand-roll a greeting button.", provenance=human,
        anchors=[AnchorSpec(repo / "web" / "greeting.ts")]))  # fmt: skip
    return repo


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BITROOT_REMIND", "on")


def prompt(repo: Path, session: str = "s1") -> dict[str, object]:
    return {"hook_event_name": "UserPromptSubmit", "prompt": PROMPT, "cwd": str(repo),
            "session_id": session}  # fmt: skip


def edit(repo: Path, path: str, session: str = "s1", tool: str = "Edit") -> dict[str, object]:
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(repo),
            "session_id": session, "tool_input": {"file_path": str(repo / path)}}  # fmt: skip


def briefed(repo: Path, settings: Settings, session: str = "s1") -> None:
    assert briefing_for(prompt(repo, session), settings)


def test_off_by_default(project: Path, bitroot_home: Path) -> None:
    settings = Settings(home=bitroot_home)
    briefed(project, settings)
    assert reminders.edit_reminder(edit(project, "src/main.py"), settings) is None


@pytest.mark.usefixtures("on")
def test_a_briefed_rule_is_reminded_once_per_prompt(project: Path, bitroot_home: Path) -> None:
    settings = Settings(home=bitroot_home)
    briefed(project, settings)
    text = reminders.edit_reminder(edit(project, "src/main.py"), settings)
    assert text is not None
    assert text.startswith("BitRoot reminder before editing src/main.py")
    assert "Greeting printed by main comes from the config" in text
    assert "Never hard-code the greeting text." in text
    assert reminders.edit_reminder(edit(project, "src/main.py"), settings) is None
    reminders.new_prompt(prompt(project), settings)
    assert reminders.edit_reminder(edit(project, "src/main.py", tool="Write"), settings)


@pytest.mark.usefixtures("on")
def test_only_rules_for_the_files_language(project: Path, bitroot_home: Path) -> None:
    settings = Settings(home=bitroot_home)
    briefed(project, settings)
    text = reminders.edit_reminder(edit(project, "src/other.py"), settings) or ""
    assert "comes from the config" in text
    assert "shared greeting button" not in text


@pytest.mark.usefixtures("on")
def test_nothing_without_a_session_outside_the_project_or_for_reads(
    project: Path, bitroot_home: Path, tmp_path: Path
) -> None:
    settings = Settings(home=bitroot_home)
    briefed(project, settings)
    assert reminders.edit_reminder(edit(project, "src/main.py", session=""), settings) is None
    outside = edit(project, "src/main.py")
    outside["tool_input"] = {"file_path": str(tmp_path / "elsewhere.py")}
    assert reminders.edit_reminder(outside, settings) is None
    read = edit(project, "src/main.py", tool="Read")
    assert reminders.edit_reminder(read, settings) is None


def test_matched_rules_first_then_briefed_rules_nearest_the_file() -> None:
    def rule(title: str, *paths: str) -> Memory:
        anchors = [SimpleNamespace(path=p) for p in paths]
        return cast(Memory, SimpleNamespace(title=title, anchors=anchors))

    near = rule("near", "src/api/views/a.py")
    far = rule("far", "lib/x.py")
    general = rule("general", "CLAUDE.md")
    other = rule("other", "web/a.tsx")
    got = reminders.applying([], [far, general, other, near], "src/api/views/b.py")
    assert [m.title for m in got] == ["near", "far"]  # unanchored only when matched
    got = reminders.applying([general, other], [far, near], "src/api/views/b.py")
    assert [m.title for m in got] == ["general", "near", "far"]
    assert [m.title for m in reminders.applying([], [other], "web/b.ts")] == ["other"]


@pytest.mark.usefixtures("on")
def test_the_hook_prints_the_reminder_as_context(project: Path, bitroot_home: Path) -> None:
    env = {"BITROOT_HOME": str(bitroot_home), "BITROOT_REMIND": "on"}
    first = runner.invoke(app, ["hook"], input=json.dumps(prompt(project)), env=env)
    assert first.exit_code == 0 and "BitRoot briefing" in first.output
    got = runner.invoke(app, ["hook"], input=json.dumps(edit(project, "src/main.py")), env=env)
    out = json.loads(got.output)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    assert "comes from the config" in out["additionalContext"]
    assert "permissionDecision" not in out
    again = runner.invoke(app, ["hook"], input=json.dumps(edit(project, "src/main.py")), env=env)
    assert again.output.strip() == ""


@pytest.mark.usefixtures("on")
def test_a_rule_the_briefing_missed_is_found_from_the_edit(
    core: Core, project: Path, bitroot_home: Path
) -> None:
    core.memory.add(project, NewMemory(
        kind=MemoryKind.CONVENTION, title="Farewell banners log through audit_trail",
        body="Call audit_trail.record after changing a farewell banner.",
        provenance=Provenance(SourceType.HUMAN, "team"),
        anchors=[AnchorSpec(project / "src" / "main.py")]))  # fmt: skip
    settings = Settings(home=bitroot_home)
    briefed(project, settings)
    change = edit(project, "src/main.py")
    change["tool_input"] = {
        "file_path": str(project / "src" / "main.py"),
        "new_string": "def farewell_banner():\n    banner = farewell()\n",
    }
    text = reminders.edit_reminder(change, settings) or ""
    assert "Farewell banners log through audit_trail" in text
