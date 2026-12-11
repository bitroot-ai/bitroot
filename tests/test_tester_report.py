"""`bitroot report` (ADR 0052): counts only, nothing sent, a prefilled public form."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from urllib.parse import parse_qs, urlparse

import pytest
from typer.testing import CliRunner

from bitroot import FEEDBACK_URL
from bitroot.interfaces.cli import report as tester
from bitroot.interfaces.cli.app import app

runner = CliRunner()
SECRET = "zebra-ledger"  # a name that must never reach the report


@pytest.fixture
def project(bitroot_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / f"{SECRET}-repo"
    (path / "src").mkdir(parents=True)
    (path / "src" / f"{SECRET}.py").write_text(f"def {SECRET}_total():\n    return 1\n")
    (path / "CLAUDE.md").write_text(f"- Never call {SECRET} directly.\n")
    assert runner.invoke(app, ["init", str(path)]).exit_code == 0
    assert runner.invoke(app, ["index", str(path)]).exit_code == 0
    monkeypatch.chdir(path)
    added = runner.invoke(
        app, ["memory", "add", "decision", f"Keep {SECRET} in cents", "--body", f"{SECRET} body"]
    )
    assert added.exit_code == 0, added.output
    return path


def test_report_is_counts_only(project: Path) -> None:
    result = runner.invoke(app, ["report", str(project)])
    assert result.exit_code == 0, result.output
    assert SECRET not in result.output
    assert str(project) not in result.output
    assert "2 indexed files; markdown 1, python 1" in result.output
    assert "added by people 1" in result.output
    assert "Nothing has been sent" in result.output
    assert "bitroot report --open" in result.output


def test_open_fills_the_public_form(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    result = runner.invoke(app, ["report", str(project), "--open"])
    assert result.exit_code == 0, result.output
    assert len(opened) == 1
    url = urlparse(opened[0])
    assert opened[0].startswith(f"{FEEDBACK_URL}/issues/new?")
    query = parse_qs(url.query)
    assert query["template"] == [tester.FORM]
    assert query["version"][0] in query["title"][0]
    assert "**BitRoot:**" in query["report"][0]
    assert SECRET not in opened[0]


def test_a_report_too_long_for_a_url_is_left_to_paste(monkeypatch: pytest.MonkeyPatch) -> None:
    report = tester.TesterReport(version="0.0.0", system="x", window_days=14)
    report.languages = {f"lang{i}": i for i in range(2000)}
    url = tester.issue_url(report)
    query = parse_qs(urlparse(url).query)
    assert "report" not in query
    assert query["template"] == [tester.FORM]


def test_hook_errors_are_reported_by_kind_only(tmp_path: Path) -> None:
    log = tmp_path / "hook.log"
    log.write_text(
        "2026-12-01T10:00:00 Traceback (most recent call last):\n"
        f'  File "/Users/someone/{SECRET}/x.py", line 1\n'
        "2026-12-02T10:00:00 briefing not recorded in the history: BitRoot was busy writing\n"
        "2026-12-03T10:00:00 index not refreshed before the briefing: timeout\n"
        "2026-11-01T10:00:00 Traceback (most recent call last):\n"
    )
    errors = tester._hook_errors(log, date(2026, 11, 24))
    assert errors == {
        "hook crashed": 1,
        "briefing not recorded (busy)": 1,
        "index not refreshed before a briefing": 1,
    }
    assert tester._hook_errors(tmp_path / "missing.log", date(2026, 1, 1)) == {}


def test_agents_are_named_from_client_names() -> None:
    assert tester._agent("claude-code") == "Claude Code"
    assert tester._agent("codex-mcp-client") == "Codex"
    assert tester._agent("Visual Studio Code") == "other MCP client"
    assert tester._agent("vscode") == "GitHub Copilot"
    assert tester._agent(None) == "other MCP client"


def test_render_lists_every_section() -> None:
    report = tester.TesterReport(
        version="1.2.3", system="Darwin arm64, Python 3.12.1", window_days=14, files=1142,
        languages={"typescript": 782}, index_state="indexed", doctor="ok",
        first_use=datetime(2026, 12, 1, tzinfo=UTC).date(), days_used=3,
        briefings={"hook": 4}, median_ms=124, p90_ms=300,
    )  # fmt: skip
    text = tester.render(report)
    assert "1,142 indexed files; typescript 782" in text
    assert "median 124 ms, p90 300 ms" in text
    assert "**days used in the last 14:** 3" in text
    assert "**Rules:** none" in text


# --- the tester wall (scripts/build_testers.py) -----------------------------------


def _builder() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "build_testers.py"
    spec = importlib.util.spec_from_file_location("build_testers", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_testers"] = module
    spec.loader.exec_module(module)
    return module


def _issue(
    number: int, login: str, labels: list[str], body: str = "", created: str = "2026-12-10"
) -> dict[str, object]:
    return {
        "number": number,
        "url": f"https://github.com/o/r/issues/{number}",
        "author": {"login": login},
        "labels": [{"name": name} for name in labels],
        "body": body,
        "createdAt": f"{created}T00:00:00Z",
    }


def _form(
    *,
    wall: bool,
    lagging: list[str],
    setup: str = "4",
    very: bool = True,
    name: str = "",
    company: str = "",
    quote: str = "",
) -> str:
    boxes = "\n".join(f"- [X] {area}" for area in lagging)
    return (
        "### bitroot report\n\n- **BitRoot:** 0.1.0b6 on Darwin\n"
        "- **Repository:** 1,142 indexed files; typescript 782, javascript 10\n"
        "- **First used:** 2026-12-01; **days used in the last 14:** 6\n\n"
        "### bitroot --version\n\n0.1.0b6\n\n"
        "### Agent you used most\n\nCodex\n\n"
        f"### Where did it lag, break or get in the way?\n\n{boxes}\n- [ ] Docs or the website\n\n"
        "### What went wrong, step by step\n\n_No response_\n\n"
        f"### How easy was it to set up? (1 = gave up, 5 = no help needed)\n\n{setup}\n\n"
        "### How useful were the briefings? (1 = noise, 5 = had what the task needed)\n\n"
        "Didn't notice them\n\n"
        "### How would you feel if you could no longer use BitRoot?\n\n"
        f"{'Very' if very else 'Not'} disappointed\n\n"
        f"### Your name\n\n{name or '_No response_'}\n\n"
        f"### Where you work\n\n{company or '_No response_'}\n\n"
        "### Your role\n\n_No response_\n\n"
        "### How many developers work in that codebase?\n\n2-5\n\n"
        f"### BitRoot in one line\n\n{quote or '_No response_'}\n\n"
        f"### Tester wall\n\n- [{'X' if wall else ' '}] List me on the tester wall\n"
    )


def test_the_wall_lists_only_consenting_labelled_testers() -> None:
    b = _builder()
    issues = [
        _issue(1, "ada", ["tester-report", "wall"], _form(wall=True, lagging=["Install"])),
        _issue(2, "bob", ["tester-report"], _form(wall=True, lagging=["Install"])),  # no label
        _issue(3, "cy", ["tester-report", "wall"], _form(wall=False, lagging=[])),  # no consent
        _issue(4, "dee", ["tester-report", "wall"], _form(wall=True, lagging=[]), "2026-12-11"),
        _issue(5, "dee", ["bug"]),
        _issue(6, "dee", ["feedback"]),
        _issue(7, "ada", ["bug"]),
    ]
    testers = b.wall(issues)
    assert [t.login for t in testers] == ["dee", "ada"]  # dee reported 2 issues, ada 1
    assert testers[0].issues == 2
    first = testers[1].reports[0]
    assert (first.agent, first.files, first.language, first.days_used) == (
        "Codex",
        1142,
        "typescript",
        6,
    )
    assert first.setup == 4 and first.briefing is None
    html = b.render_wall(testers)
    assert "@dee" in html and "@ada" in html
    assert "bob" not in html and "cy" not in html
    assert "setup 4/5" in html


def test_lag_counts_use_every_report_and_name_nobody() -> None:
    b = _builder()
    issues = [
        _issue(1, "ada", ["tester-report", "wall"], _form(wall=True, lagging=["Install"])),
        _issue(2, "bob", ["tester-report"], _form(wall=False, lagging=["Install", "Speed (x)"])),
        _issue(3, "cy", ["tester-report"], _form(wall=False, lagging=[], setup="2", very=False)),
        _issue(4, "dee", ["bug"]),
    ]
    html = b.render_lagging(issues)
    assert "<b>2 of 3</b>" in html  # Install
    assert "<b>1 of 3</b>" in html  # Speed
    assert "<b>3.3</b>" in html  # average setup rating (4, 4, 2)
    assert "<b>2 of 3</b><span>would be very disappointed" in html
    for login in ("ada", "bob", "cy", "dee"):
        assert login not in html


def test_the_page_is_filled_between_markers_and_empty_states_show() -> None:
    b = _builder()
    page = b.PAGE.read_text(encoding="utf-8")
    built = b.build(page, [])
    assert "No testers on the wall yet" in built
    assert "No tester reports yet" in built
    assert b.build(built, []) == built  # stable when nothing changed
    escaped = b.render_wall(
        b.wall([_issue(1, "<x>", ["tester-report", "wall"], _form(wall=True, lagging=[]))])
    )
    assert "<x>" not in escaped and "&lt;x&gt;" in escaped


def test_names_workplaces_and_quotes_are_optional_and_escaped() -> None:
    b = _builder()
    issues = [
        _issue(1, "ada", ["tester-report", "wall"], _form(
            wall=True, lagging=[], name="Ada L", company="Acme <Pay>",
            quote='"It caught a <rule> my agent kept breaking."',
        )),
        _issue(2, "bob", ["tester-report", "wall"], _form(wall=True, lagging=[])),
        _issue(3, "cy", ["tester-report"], _form(
            wall=False, lagging=[], name="Cy", company="Secret Co", quote="Hidden",
        )),
    ]  # fmt: skip
    testers = b.wall(issues)
    voices = b.render_voices(testers)
    assert "Acme &lt;Pay&gt;" in voices and "<Pay>" not in voices
    assert "It caught a &lt;rule&gt; my agent kept breaking." in voices
    assert '"It' not in voices  # the tester's own quote marks are dropped
    assert "Secret Co" not in voices and "Hidden" not in voices  # not on the wall
    table = b.render_wall(testers)
    assert "<b>Ada L</b>" in table and "@bob" in table
    assert b.render_voices(b.wall([issues[1]])) == "<!-- none yet -->"


def test_the_home_page_previews_the_wall_with_open_places() -> None:
    b = _builder()
    empty = b.render_home([], 0)
    assert "Be the first" in empty and 'class="open"' not in empty  # no empty slots
    issues = [
        _issue(1, "ada", ["tester-report", "wall"], _form(
            wall=True, lagging=[], name="Ada L", company="Acme", quote="Useful.",
        )),
        _issue(2, "ada", ["bug"]),
        _issue(3, "bob", ["tester-report"], _form(wall=False, lagging=[], name="Bob")),
    ]  # fmt: skip
    html = b.render_home(b.wall(issues), 2)
    assert "1 on the wall · 2 reports" in html
    assert "Ada L<small>Acme</small>" in html and "1 issue<" in html
    assert "\u201cUseful.\u201d<small>Ada L, Acme</small>" in html
    assert "Bob" not in html
    assert html.count('class="open"') == b.HOME_ROWS - 1
    home = b.HOME.read_text(encoding="utf-8")
    assert b.build_home(b.build_home(home, issues), issues) == b.build_home(home, issues)


def test_a_quick_note_counts_its_one_stage() -> None:
    b = _builder()
    body = (
        "### Where did it lag, break or get in the way?\n\nInstall\n\n"
        "### What happened\n\nIt hung.\n\n"
        "### How easy was it to set up? (1 = gave up, 5 = no help needed)\n\n2\n"
    )
    report = b.parse_report(_issue(9, "zed", ["tester-report"], body))
    assert report.lagging == ["Install"] and report.setup == 2
    assert "<b>1 of 1</b>" in b.render_lagging([_issue(9, "zed", ["tester-report"], body)])


def test_web_notes_are_listed_by_name_without_a_github_link() -> None:
    b = _builder()
    body = (
        "### Where did it lag, break or get in the way?\n\nInstall\n\n"
        "### Your name\n\nGrace H\n\n### Where you work\n\nAcme\n\n"
        "### Tester wall\n\n- [X] List me on the tester wall\n"
    )
    nameless = body.replace("Grace H", "_No response_")
    labels = ["tester-report", "web-note", "wall"]
    issues = [_issue(1, "owner", labels, body), _issue(2, "owner", labels, nameless)]
    testers = b.wall(issues)
    assert [t.login for t in testers] == ["web:Grace H"]  # a nameless web note is not listed
    html = b.render_wall(testers)
    assert "<b>Grace H</b>" in html and "github.com/owner" not in html and "@owner" not in html
    assert "Grace H<small>Acme</small>" in b.render_home(testers, 2)
