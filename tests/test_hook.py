"""`bitroot hook`: the Claude Code prompt hook and its installer (ADR 0030)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.memory import MemoryKind, Provenance, SourceType
from bitroot.interfaces import briefing as briefing_module
from bitroot.interfaces.cli.app import app
from bitroot.interfaces.cli.hook import briefing_for, install, uninstall
from bitroot.services.memory import AnchorSpec, NewMemory

runner = CliRunner()
PROMPT = "change the greeting printed by main"


@pytest.fixture
def project(core: Core, repo: Path) -> Path:
    (repo / "src" / "main.py").write_text("def print_greeting():\n    print('hi')\n")
    core.projects.init_project(repo)
    core.index.index_project(repo)
    core.memory.add(
        repo,
        NewMemory(
            kind=MemoryKind.CONSTRAINT,
            title="Greeting printed by main comes from the config",
            body="Never hard-code the greeting text.",
            provenance=Provenance(SourceType.HUMAN, "team"),
            anchors=[AnchorSpec(repo / "src" / "main.py")],
        ),
    )
    return repo


def event(repo: Path, prompt: str = PROMPT, session: str = "s1") -> dict[str, object]:
    return {"prompt": prompt, "cwd": str(repo / "src"), "session_id": session}


def test_first_prompt_gets_a_briefing_with_the_rule(project: Path, bitroot_home: Path) -> None:
    text = briefing_for(event(project), Settings(home=bitroot_home))
    assert text is not None
    assert text.startswith("BitRoot briefing")
    assert "Greeting printed by main comes from the config" in text
    assert len(text) <= briefing_module.MAX_CHARS
    assert PROMPT not in text  # the prompt is already in the agent's context
    assert "src/main.py:" in text  # a compact code pointer


def test_a_project_with_few_rules_is_briefed_all_of_them(
    core: Core, project: Path, bitroot_home: Path
) -> None:
    """A rule whose words the prompt does not share still reaches the agent when the
    project has only a few rules (ADR 0094); a later prompt does not repeat it."""
    core.memory.add(
        project,
        NewMemory(
            kind=MemoryKind.CONSTRAINT,
            title="Every schema change gets a migration",
            body="Add a revision under migrations/ for any table change.",
            provenance=Provenance(SourceType.HUMAN, "team"),
        ),
    )
    text = briefing_for(event(project), Settings(home=bitroot_home)) or ""
    assert "Greeting printed by main comes from the config" in text
    assert "Every schema change gets a migration" in text
    assert text.index("Greeting printed") < text.index("Every schema change")  # matched first
    later = briefing_for(event(project, "now also print the date"), Settings(home=bitroot_home))
    assert "Every schema change" not in (later or "")


def test_only_a_small_rule_set_is_added_in_full(core: Core, project: Path) -> None:
    rules = core.memory.list_memories(project)
    assert len(briefing_module._rest_of_small_set(rules, [])) == len(rules)
    for i in range(briefing_module.SMALL_RULE_SET):
        core.memory.add(
            project,
            NewMemory(
                kind=MemoryKind.CONSTRAINT,
                title=f"Invoices round rule {i}",
                body="Invoices round to whole cents before tax.",
                provenance=Provenance(SourceType.HUMAN, "team"),
            ),
        )
    many = core.memory.list_memories(project)
    assert len(many) > briefing_module.SMALL_RULE_SET
    assert briefing_module._rest_of_small_set(many, []) == []


def test_long_rules_never_push_out_code_pointers(
    core: Core, project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(briefing_module, "MAX_CHARS", 1500)
    for n in range(8):
        core.memory.add(
            project,
            NewMemory(
                kind=MemoryKind.CONVENTION,
                title=f"Greeting printing rule {n}",
                body="The greeting printed by main: " + "explained at length. " * 11,
                provenance=Provenance(SourceType.HUMAN, "team"),
            ),
        )
    text = briefing_for(event(project), Settings(home=bitroot_home)) or ""
    assert len(text) <= briefing_module.MAX_CHARS
    assert "src/main.py:" in text and "briefing shortened" not in text
    rules = [line for line in text.splitlines() if line.startswith("- convention: Greeting")]
    assert len(rules) >= 6
    assert any(" — " not in line for line in rules)  # later rules by title only


def test_later_prompts_get_only_new_rules(project: Path, bitroot_home: Path) -> None:
    settings = Settings(home=bitroot_home)
    assert briefing_for(event(project), settings)
    assert briefing_for(event(project, PROMPT + " again please"), settings) is None
    # a new session starts over
    assert briefing_for(event(project, session="s2"), settings)


def test_a_later_prompt_names_rules_whose_code_changed_in_the_session(
    project: Path, bitroot_home: Path
) -> None:
    """ADR 0064: after the agent edits anchored code, the next briefing says which rules
    describe it, once; rules stale before the session are not blamed on it."""
    settings = Settings(home=bitroot_home)
    assert briefing_for(event(project), settings)
    (project / "src" / "main.py").write_text("def print_greeting():\n    print('hello')\n")
    text = briefing_for(event(project, PROMPT + " now run it"), settings) or ""
    assert text.startswith(briefing_module.CHANGED_HEADER)
    assert "constraint: Greeting printed by main comes from the config" in text
    assert briefing_for(event(project, PROMPT + " and again"), settings) is None
    # A new session finds the rule already stale: not its change, so no note.
    assert briefing_for(event(project, session="s2"), settings)
    assert briefing_for(event(project, PROMPT + " now run it", "s2"), settings) is None


@pytest.mark.parametrize("prompt", ["/clear", "!ls -la here", "# remember this one", "fix it", ""])
def test_commands_and_short_prompts_get_nothing(
    project: Path, bitroot_home: Path, prompt: str
) -> None:
    assert briefing_for(event(project, prompt), Settings(home=bitroot_home)) is None


def test_outside_a_project_and_when_off_it_says_nothing(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(home=bitroot_home)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert briefing_for({"prompt": PROMPT, "cwd": str(elsewhere)}, settings) is None
    monkeypatch.setenv("BITROOT_HOOK", "off")
    assert briefing_for(event(project), settings) is None


def test_the_command_prints_hook_json_and_stays_silent_on_errors(
    project: Path, bitroot_home: Path
) -> None:
    result = runner.invoke(app, ["hook"], input=json.dumps(event(project)))
    assert result.exit_code == 0
    out = json.loads(result.output)["hookSpecificOutput"]
    assert out["hookEventName"] == "UserPromptSubmit"
    assert "Greeting printed by main" in out["additionalContext"]
    broken = runner.invoke(app, ["hook"], input="{not json")
    assert broken.exit_code == 0
    assert broken.output == ""
    assert "JSONDecodeError" in (bitroot_home / "hook.log").read_text()


# -- installing ---------------------------------------------------------------------------


def settings_file(config: Path) -> Path:
    return config / "settings.json"


def test_install_keeps_other_settings_and_is_idempotent(isolated_agent_config: Path) -> None:
    path = settings_file(isolated_agent_config)
    other = {"hooks": [{"type": "command", "command": "other-tool prompt-hook"}]}
    path.write_text(json.dumps({"theme": "dark", "hooks": {"UserPromptSubmit": [other]}}))
    assert install("/opt/bitroot", True, False).status == "installed"
    data = json.loads(path.read_text())
    assert data["theme"] == "dark"
    groups = data["hooks"]["UserPromptSubmit"]
    assert groups[0] == other
    assert groups[1]["hooks"][0]["command"].endswith("/opt/bitroot hook")
    assert (isolated_agent_config / "settings.json.bitroot-backup").exists()
    assert install("/opt/bitroot", True, False).status == "already_installed"
    assert install("/new/bitroot", True, False).status == "updated"
    commands = [
        h["command"]
        for g in json.loads(path.read_text())["hooks"]["UserPromptSubmit"]
        for h in g["hooks"]
    ]
    assert sum("bitroot hook" in c for c in commands) == 1
    assert "Removed" in uninstall()
    assert json.loads(path.read_text())["hooks"]["UserPromptSubmit"] == [other]
    assert uninstall() == "The BitRoot hook is not installed."


def test_install_asks_and_never_rewrites_a_broken_file(isolated_agent_config: Path) -> None:
    path = settings_file(isolated_agent_config)
    assert install("/opt/bitroot", False, False).status == "shown"
    assert not path.exists()
    path.write_text("{ broken")
    link = install("/opt/bitroot", True, False)
    assert link.status == "failed"
    assert path.read_text() == "{ broken"


def test_setup_installs_the_hook_unless_told_not_to(
    bitroot_home: Path, repo: Path, isolated_agent_config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bitroot.interfaces.cli.agents.ClaudeCode.connect", _fake_connect)
    result = runner.invoke(app, ["setup", str(repo), "--yes", "--json", "--no-hook"])
    assert json.loads(result.output)["hook"] is None
    assert not settings_file(isolated_agent_config).exists()
    result = runner.invoke(app, ["setup", str(repo), "--yes", "--json"])
    assert json.loads(result.output)["hook"]["status"] == "installed"
    assert "bitroot hook" in settings_file(isolated_agent_config).read_text()


def _fake_connect(
    self: object, root: Path, exe: str, assume_yes: bool, interactive: bool
) -> object:
    from bitroot.interfaces.cli.agents import AgentLink

    return AgentLink("claude", "already_connected")


def test_codex_prompt_events_get_the_same_briefing(project: Path, bitroot_home: Path) -> None:
    """Codex's UserPromptSubmit input has the same prompt, cwd and session_id fields,
    plus fields Claude Code does not send; the hook reads only the shared ones."""
    codex_event = {
        "hook_event_name": "UserPromptSubmit",
        "session_id": "codex-1",
        "turn_id": "t1",
        "transcript_path": None,
        "cwd": str(project),
        "model": "gpt-x",
        "prompt": PROMPT,
    }
    text = briefing_for(codex_event, Settings(home=bitroot_home)) or ""
    assert "Greeting printed by main comes from the config" in text


def test_hook_installs_into_codex_only_when_asked_for(
    isolated_agent_config: Path, codex_home: Path
) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["hook", "install", "--agent", "codex", "--yes"])
    assert result.exit_code == 0, result.output
    assert "/hooks" in result.output  # Codex asks the user to review new hooks
    hooks = json.loads((codex_home / "hooks.json").read_text())
    assert hooks["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"].endswith(" hook")
    assert not settings_file(isolated_agent_config).exists()  # Claude Code untouched
    removed = runner.invoke(app, ["hook", "uninstall", "--agent", "codex"])
    assert "Removed" in removed.output
    assert "UserPromptSubmit" not in json.loads((codex_home / "hooks.json").read_text())["hooks"]
    bad = runner.invoke(app, ["hook", "install", "--agent", "windsurf", "--yes"])
    assert bad.exit_code != 0


def test_a_long_imported_rule_ends_on_a_whole_sentence(
    core: Core, project: Path, bitroot_home: Path
) -> None:
    sentence = "The greeting printed by main is read from the config file at start. "
    core.memory.add(
        project,
        NewMemory(
            kind=MemoryKind.INSTRUCTION,
            title="CLAUDE.md: Greeting printed by main",
            body=sentence * 6,
            provenance=Provenance(SourceType.SYSTEM, "bitroot", "import:CLAUDE.md#greeting"),
            anchors=[AnchorSpec(project / "src" / "main.py")],
        ),
    )
    text = briefing_for(event(project), Settings(home=bitroot_home)) or ""
    line = next(line for line in text.splitlines() if "CLAUDE.md: Greeting" in line)
    assert line.endswith("at start. (more in CLAUDE.md)")
    assert "…" not in line


# -- capture at the end of a session (ADR 0068) -------------------------------------------


def _transcript(tmp: Path, *tools: str) -> Path:
    path = tmp / "transcript.jsonl"
    rows = [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": t}]}}
        for t in tools
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return path


def stop(
    repo: Path, transcript: Path, session: str = "s1", active: bool = False, said: str = ""
) -> str:
    payload = {
        "hook_event_name": "Stop",
        "cwd": str(repo),
        "session_id": session,
        "transcript_path": str(transcript),
        "stop_hook_active": active,
        "last_assistant_message": said,
    }
    return runner.invoke(app, ["hook"], input=json.dumps(payload)).output


def test_stop_asks_once_after_edits_when_capture_is_on(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    edited = _transcript(tmp_path, "Read", "Edit")
    assert stop(project, edited) == ""  # off by default
    monkeypatch.setenv("BITROOT_CAPTURE", "ask")
    out = json.loads(stop(project, edited))
    assert out["decision"] == "block"
    assert "LESSON:" in out["reason"] and "without using tools" in out["reason"]
    assert stop(project, edited) == ""  # once per session
    assert stop(project, edited, session="s2", active=True) == ""  # never loops


def test_stop_stays_quiet_without_edits_after_a_suggestion_or_outside_a_project(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_CAPTURE", "ask")
    assert stop(project, _transcript(tmp_path, "Read", "Grep")) == ""
    done = _transcript(tmp_path, "Edit", "mcp__bitroot__record_engineering_memory")
    assert stop(project, done, session="s3") == ""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    assert stop(elsewhere, _transcript(tmp_path, "Edit"), session="s4") == ""


def test_claude_install_adds_and_removes_the_stop_hook(isolated_agent_config: Path) -> None:
    path = settings_file(isolated_agent_config)
    assert install("/opt/bitroot", True, False).status == "installed"
    hooks = json.loads(path.read_text())["hooks"]
    assert hooks["Stop"][0]["hooks"][0]["command"].endswith("/opt/bitroot hook")
    del hooks["Stop"]
    path.write_text(json.dumps({"hooks": hooks}))
    assert install("/opt/bitroot", True, False).status == "updated"  # restores Stop
    uninstall()
    assert "Stop" not in json.loads(path.read_text()).get("hooks", {})


def test_stop_without_a_transcript_asks_when_the_tree_changed(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_CAPTURE", "ask")
    missing = tmp_path / "never-written.jsonl"
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(["git", "add", "-A"], cwd=project, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"],
                   cwd=project, check=True)  # fmt: skip
    assert stop(project, missing, session="s5") == ""
    (project / "src" / "main.py").write_text("print('changed')\n")
    assert json.loads(stop(project, missing, session="s6"))["decision"] == "block"


def test_stop_files_the_reply_lessons_as_suggestions(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.config import Settings
    from bitroot.core import Core

    monkeypatch.setenv("BITROOT_CAPTURE", "ask")
    edited = _transcript(tmp_path, "Edit")
    assert json.loads(stop(project, edited, session="r1"))["decision"] == "block"
    said = (
        "Done.\n"
        "LESSON: constraint | Amounts are integer paise | Razorpay rejects decimals. "
        "| src/main.py\n"
        "- LESSON: convention | Run make check before commits | CI runs it. | nowhere.py\n"
        "LESSON: opinion | not a kind | ignored | src/main.py\n"
        "LESSON: bug | x | too short title is dropped\n"
    )
    assert stop(project, edited, session="r1", active=True, said=said) == ""
    assert stop(project, edited, session="r1", active=True, said=said) == ""  # files once
    with Core.open(Settings.from_env()) as core:
        found = core.memory_review.list_suggestions(project)
    titles = sorted(s.title for s in found)
    assert titles == ["Amounts are integer paise", "Run make check before commits"]
    paise = next(s for s in found if s.title.startswith("Amounts"))
    assert paise.provenance.author == "claude-code"
    assert [a.path for a in paise.anchors] == ["src/main.py"]
    assert [e.ref for e in paise.evidence] == ["src/main.py"]


def test_stop_reply_none_and_tool_mode(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.interfaces.capture import parse_lessons

    assert parse_lessons("LESSON: none") == []
    monkeypatch.setenv("BITROOT_CAPTURE", "ask-tool")
    out = json.loads(stop(project, _transcript(tmp_path, "Edit"), session="t1"))
    assert "record_engineering_memory" in out["reason"]


def test_listen_files_stated_rules_without_a_model(
    project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.config import Settings
    from bitroot.core import Core
    from bitroot.interfaces.capture import rule_sentences

    prompt = (
        "Add a farewell message to main. Every greeting must come from src/main.py, "
        "because translators edit it. The farewell must be short."
    )
    assert rule_sentences(prompt) == [
        "Every greeting must come from src/main.py, because translators edit it."
    ]  # "The farewell must be short" is about this task, not a standing rule
    monkeypatch.setenv("BITROOT_CAPTURE", "off")
    briefing_for(event(project, prompt, "l0"), Settings(home=bitroot_home))
    with Core.open(Settings(home=bitroot_home)) as core:
        assert core.memory_review.list_suggestions(project) == []  # turned off
    monkeypatch.delenv("BITROOT_CAPTURE", raising=False)  # on by default (ADR 0077)
    text = briefing_for(event(project, prompt, "l1"), Settings(home=bitroot_home))
    assert text is not None  # the briefing still comes
    with Core.open(Settings(home=bitroot_home)) as core:
        found = core.memory_review.list_suggestions(project)
    assert [s.title for s in found] == ["Every greeting must come from src/main.py"]
    assert found[0].provenance.source_type is SourceType.SYSTEM
    assert [a.path for a in found[0].anchors] == ["src/main.py"]
    briefing_for(event(project, prompt, "l2"), Settings(home=bitroot_home))  # said again
    with Core.open(Settings(home=bitroot_home)) as core:
        assert len(core.memory_review.list_suggestions(project)) == 1


def test_listen_keeps_a_rule_whose_file_is_not_indexed_yet(
    project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.config import Settings
    from bitroot.core import Core

    (project / "src" / "fresh.py").write_text("x = 1\n")  # created, not indexed
    monkeypatch.delenv("BITROOT_CAPTURE", raising=False)
    prompt = "Every handler must read settings from src/fresh.py, never from os.environ."
    briefing_for(event(project, prompt, "n1"), Settings(home=bitroot_home))
    with Core.open(Settings(home=bitroot_home)) as core:
        found = core.memory_review.list_suggestions(project)
    assert [s.title for s in found] == ["Every handler must read settings from src/fresh.py"]
    assert found[0].anchors == []


def test_first_briefing_reminds_about_waiting_suggestions_once_a_day(
    project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("BITROOT_CAPTURE", raising=False)
    settings = Settings(home=bitroot_home)
    said = "Every greeting must come from src/main.py, because translators edit it."
    first = briefing_for(event(project, said, "d1"), settings)
    assert first is not None and "1 suggested memory waits" in first  # just filed
    later = briefing_for(event(project, PROMPT, "d2"), settings)  # new session, same day
    assert later is not None and "suggested" not in later


def test_first_briefing_tells_the_user_how_few_rules_it_carried(
    core: Core, project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for i in range(12):
        core.memory.add(
            project,
            NewMemory(
                kind=MemoryKind.CONSTRAINT,
                title=f"Unrelated billing rule {i}",
                body="Invoices round to whole cents before tax. " * 10,
                provenance=Provenance(SourceType.HUMAN, "team"),
            ),
        )
    notes: list[str] = []
    text = briefing_for(event(project), Settings(home=bitroot_home), notes)
    assert text is not None and len(notes) == 1
    assert notes[0].startswith("BitRoot: briefed ") and "of 13 rules" in notes[0]
    assert "{tokens}" not in notes[0]
    later: list[str] = []
    briefing_for(
        event(project, "now also print the date beside it"), Settings(home=bitroot_home), later
    )
    assert later == []  # once per session
    monkeypatch.setenv("BITROOT_QUIET", "on")
    quiet: list[str] = []
    briefing_for(event(project, session="s2"), Settings(home=bitroot_home), quiet)
    assert quiet == []


def test_no_savings_note_when_the_briefing_is_not_smaller(
    project: Path, bitroot_home: Path
) -> None:
    notes: list[str] = []
    assert briefing_for(event(project, session="small"), Settings(home=bitroot_home), notes)
    assert notes == []  # one short rule: the briefing is larger than all the rules


def test_savings_report_totals_first_briefings(
    core: Core, project: Path, bitroot_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_HOME", str(bitroot_home))
    empty = runner.invoke(app, ["savings"])
    assert "No briefings recorded yet" in empty.output
    for i in range(12):
        core.memory.add(
            project,
            NewMemory(
                kind=MemoryKind.CONSTRAINT,
                title=f"Unrelated billing rule {i}",
                body="Invoices round to whole cents before tax. " * 10,
                provenance=Provenance(SourceType.HUMAN, "team"),
            ),
        )
    settings = Settings(home=bitroot_home)
    briefing_for(event(project, session="a"), settings)
    briefing_for(event(project, "now also print the date beside it", session="a"), settings)
    briefing_for(event(project, session="b"), settings)
    got = json.loads(runner.invoke(app, ["savings", "--json"]).output)
    assert got["first_briefings"] == 2  # later prompts of a session are not counted
    assert got["projects"] == 1 and got["rules_median"] == 13
    assert got["tokens_kept_out"] > 0
    text = runner.invoke(app, ["savings", "-p", str(project)]).output
    assert "Kept out of context" in text and "context size only" in text
    other = json.loads(runner.invoke(app, ["savings", "--json", "-p", "/elsewhere"]).output)
    assert other["first_briefings"] == 0


def test_first_briefing_names_the_tests_that_cover_the_pointed_code(
    core: Core, repo: Path, bitroot_home: Path
) -> None:
    """ADR 0101: agents left existing tests failing because the briefing named the code
    but not its tests."""
    (repo / "src" / "main.py").write_text("def print_greeting():\n    print('hi')\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_output.py").write_text(
        "from src import main\n\n\ndef test_it():\n    main.print_greeting()\n"
    )
    core.projects.init_project(repo)
    core.index.index_project(repo)
    text = briefing_for(event(repo), Settings(home=bitroot_home))
    assert text is not None and "src/main.py:" in text
    assert briefing_module.TESTS_TITLE in text
    assert "- tests/test_output.py" in text
    assert text.count("tests/test_output.py") == 1  # not also a code pointer
    assert len(text) <= briefing_module.MAX_CHARS


def test_no_tests_line_when_nothing_covers_the_code(project: Path, bitroot_home: Path) -> None:
    text = briefing_for(event(project), Settings(home=bitroot_home))
    assert text is not None and briefing_module.TESTS_TITLE not in text


def post_bash(repo: Path, command: str, output: str, session: str = "s1") -> None:
    payload = {
        "hook_event_name": "PostToolUse",
        "cwd": str(repo),
        "session_id": session,
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "tool_response": {"stdout": output},
    }
    runner.invoke(app, ["hook"], input=json.dumps(payload))


def test_ask_struggle_asks_only_after_a_failure_the_session_got_past(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0103: the Stop ask costs a model call, so it is spent only on sessions that
    debugged something."""
    monkeypatch.setenv("BITROOT_CAPTURE", "ask-struggle")
    edited = _transcript(tmp_path, "Read", "Edit")

    post_bash(project, "uv run pytest -q", "5 passed", session="easy")
    assert stop(project, edited, session="easy") == ""  # nothing failed: no ask

    post_bash(project, "uv run pytest -q", "Traceback (most recent call last):\n...", "hard")
    post_bash(project, "uv run pytest -q", "6 passed", session="hard")
    out = json.loads(stop(project, edited, session="hard"))
    assert out["decision"] == "block" and "LESSON:" in out["reason"]

    said = "LESSON: constraint | Greeting comes from config | tests read it | src/main.py"
    assert stop(project, edited, session="hard", active=True, said=said) == ""
    with Core.open(Settings(home=bitroot_home)) as core:
        titles = [s.title for s in core.memory_review.list_suggestions(project)]
    assert "Greeting comes from config" in titles


def test_ask_struggle_ignores_a_failure_never_fixed(
    project: Path, bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_CAPTURE", "ask-struggle")
    edited = _transcript(tmp_path, "Read", "Edit")
    post_bash(project, "npx tsc -p .", "error TS2304: Cannot find name", session="stuck")
    assert stop(project, edited, session="stuck") == ""


def test_code_pointers_are_labelled_as_unchecked_hints() -> None:
    from bitroot.interfaces.briefing import CODE_TITLE

    assert CODE_TITLE.startswith("Code to look at first")  # evaluation scripts parse this
    assert "not checked" in CODE_TITLE and "verify" in CODE_TITLE
