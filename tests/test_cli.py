from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot import __version__
from bitroot.interfaces.cli.app import app

runner = CliRunner()


def test_version(bitroot_home: Path) -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_init_then_status_human_output(bitroot_home: Path, repo: Path) -> None:
    init = runner.invoke(app, ["init", str(repo)])
    assert init.exit_code == 0, init.output
    assert "Initialized project 'sample-repo'" in init.output

    again = runner.invoke(app, ["init", str(repo)])
    assert "Already initialized" in again.output

    status = runner.invoke(app, ["status", str(repo / "src")])
    assert status.exit_code == 0, status.output
    assert "sample-repo" in status.output
    assert "never indexed" in status.output


def test_json_output_is_structured(bitroot_home: Path, repo: Path) -> None:
    init = runner.invoke(app, ["init", str(repo), "--json"])
    payload = json.loads(init.output)
    assert payload["created"] is True
    assert payload["project"]["root_path"] == str(repo.resolve())

    status = json.loads(runner.invoke(app, ["status", str(repo), "--json"]).output)
    assert status["project"]["id"] == payload["project"]["id"]
    assert status["index_state"] == "never_indexed"

    listing = json.loads(runner.invoke(app, ["projects", "--json"]).output)
    assert [p["name"] for p in listing["projects"]] == ["sample-repo"]


def test_status_outside_project_fails_cleanly(bitroot_home: Path, repo: Path) -> None:
    result = runner.invoke(app, ["status", str(repo)])
    assert result.exit_code == 1
    assert "No BitRoot project" in result.output


def test_errors_are_structured_in_json_mode(bitroot_home: Path, tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", str(tmp_path / "missing"), "--json"])
    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == "invalid_path"


def test_cli_writes_nothing_into_the_repository(bitroot_home: Path, repo: Path) -> None:
    before = sorted(p.relative_to(repo) for p in repo.rglob("*"))
    runner.invoke(app, ["init", str(repo)])
    runner.invoke(app, ["status", str(repo)])
    assert sorted(p.relative_to(repo) for p in repo.rglob("*")) == before
    assert (bitroot_home / "bitroot.db").exists()


def test_index_then_status(bitroot_home: Path, repo: Path) -> None:
    runner.invoke(app, ["init", str(repo)])
    (repo / "logo.png").write_bytes(b"\x89PNG\x00\x00")

    first = runner.invoke(app, ["index", str(repo)])
    assert first.exit_code == 0, first.output
    assert "Indexed 1 file " in first.output
    assert "1 added" in first.output
    assert "Skipped: binary 1" in first.output

    status = runner.invoke(app, ["status", str(repo)])
    assert "Index:      indexed" in status.output
    assert "Files:      1" in status.output
    assert "python 1" in status.output

    payload = json.loads(runner.invoke(app, ["index", str(repo), "--json"]).output)
    assert payload["status"] == "succeeded"
    assert payload["changes"] == {"added": 0, "modified": 0, "deleted": 0, "unchanged": 1}

    status_json = json.loads(runner.invoke(app, ["status", str(repo), "--json"]).output)
    assert status_json["index_state"] == "indexed"
    assert status_json["file_count"] == 1
    assert status_json["last_run"]["id"] == payload["id"]


def test_index_outside_project_fails_cleanly(bitroot_home: Path, repo: Path) -> None:
    result = runner.invoke(app, ["index", str(repo), "--json"])
    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == "project_not_found"


def test_index_writes_nothing_into_the_repository(bitroot_home: Path, repo: Path) -> None:
    before = sorted(p.relative_to(repo) for p in repo.rglob("*"))
    runner.invoke(app, ["init", str(repo)])
    assert runner.invoke(app, ["index", str(repo)]).exit_code == 0
    assert sorted(p.relative_to(repo) for p in repo.rglob("*")) == before


def test_outline_command(bitroot_home: Path, repo: Path) -> None:
    (repo / "src" / "svc.py").write_text(
        'import os\n\nclass Svc:\n    """Doc."""\n    def run(self) -> None:\n        pass\n'
    )
    runner.invoke(app, ["init", str(repo)])
    index = runner.invoke(app, ["index", str(repo)])
    assert "Parsed 2 changed files" in index.output

    result = runner.invoke(app, ["outline", str(repo / "src" / "svc.py")])
    assert result.exit_code == 0, result.output
    assert "class     class Svc  L3-6" in result.output
    assert "method    def run(self) -> None  L5-6" in result.output
    assert "L1  os" in result.output

    payload = json.loads(
        runner.invoke(app, ["outline", str(repo / "src" / "svc.py"), "--json"]).output
    )
    assert payload["parse_status"] == "parsed"
    assert [s["qualified_name"] for s in payload["symbols"]] == ["Svc", "Svc.run"]

    status = runner.invoke(app, ["status", str(repo)])
    assert "Structure:  2 symbols, 1 imports" in status.output

    missing = runner.invoke(app, ["outline", str(repo / "nope.py"), "--json"])
    assert json.loads(missing.output)["error"]["code"] == "file_not_indexed"


def test_memory_commands_end_to_end(
    bitroot_home: Path, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BITROOT_AUTHOR", "ada")
    monkeypatch.chdir(repo)
    service = repo / "src" / "pay.py"
    service.write_text("def charge(amount):\n    return amount * 100\n")
    runner.invoke(app, ["init"])
    runner.invoke(app, ["index"])

    added = runner.invoke(
        app,
        ["memory", "add", "decision", "Charge in cents", "--body", "-", "-t", "billing",
         "-s", "src/pay.py::charge", "--json"],
        input="Avoids float rounding.\n",
    )  # fmt: skip
    assert added.exit_code == 0, added.output
    memory = json.loads(added.output)
    assert memory["body"] == "Avoids float rounding."
    assert memory["provenance"] == {"source_type": "human", "author": "ada", "source_ref": None}
    assert memory["anchors"][0]["symbol"] == "charge"
    short = memory["id"][:8]

    scoped = runner.invoke(
        app,
        ["memory", "add", "convention", "Changes get a migration", "--scope", "database",
         "--json"],
    )  # fmt: skip
    assert json.loads(scoped.output)["tags"] == ["scope:database"]
    unknown = runner.invoke(
        app, ["memory", "add", "convention", "X", "--scope", "payments", "--json"]
    )
    assert unknown.exit_code != 0
    assert "unknown scope 'payments'" in json.loads(unknown.output)["error"]["message"]
    runner.invoke(app, ["memory", "retract", json.loads(scoped.output)["id"][:8], "--reason", "x"])

    listing = runner.invoke(app, ["memory", "list"])
    assert f"{short}  decision    verified  Charge in cents" in listing.output
    assert "#billing  src/pay.py::charge" in listing.output

    service.write_text("def charge(amount):\n    return round(amount * 100)\n")
    runner.invoke(app, ["index"])
    assert "[needs review]" in runner.invoke(app, ["memory", "list", "--review"]).output
    assert "1 need review" in runner.invoke(app, ["status"]).output

    shown = runner.invoke(app, ["memory", "show", short])
    assert "src/pay.py::charge: symbol changed since verification" in shown.output
    assert "created by ada" in shown.output

    verified = runner.invoke(app, ["memory", "verify", short, "--note", "still cents"])
    assert verified.exit_code == 0, verified.output
    assert runner.invoke(app, ["memory", "list", "--review"]).output.startswith("No memories")

    retracted = runner.invoke(app, ["memory", "retract", short, "--reason", "moved to units"])
    assert retracted.exit_code == 0
    assert "(retracted)" in runner.invoke(app, ["memory", "list", "--all"]).output


def test_memory_errors_are_structured(bitroot_home: Path, repo: Path) -> None:
    runner.invoke(app, ["init", str(repo)])
    bad_symbol = runner.invoke(
        app, ["memory", "add", "note", "x", "-s", "no-separator", "-p", str(repo), "--json"]
    )
    assert json.loads(bad_symbol.output)["error"]["code"] == "invalid_input"
    missing = runner.invoke(app, ["memory", "show", "abcdef12", "-p", str(repo), "--json"])
    assert json.loads(missing.output)["error"]["code"] == "memory_not_found"
    bad_kind = runner.invoke(app, ["memory", "add", "opinion", "x", "-p", str(repo)])
    assert bad_kind.exit_code == 2  # rejected by the CLI before reaching the Core


def test_index_full_rereads(bitroot_home: Path, repo: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["init", str(repo)]).exit_code == 0
    assert runner.invoke(app, ["index", str(repo)]).exit_code == 0
    result = runner.invoke(app, ["index", str(repo), "--full", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["changes"]["unchanged"] == 1


def test_memory_anchors_resolve_against_the_project_from_anywhere(
    bitroot_home: Path, repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression: with -p ROOT, a relative --file/--symbol was taken from the current
    directory only, so an agent in a subfolder or elsewhere got "outside project",
    although the MCP tools take the same path from the project root."""
    runner.invoke(app, ["init", str(repo)])
    runner.invoke(app, ["index", str(repo)])
    (repo / "src" / "pkg").mkdir()
    for cwd in (tmp_path, repo / "src" / "pkg"):
        monkeypatch.chdir(cwd)
        added = runner.invoke(
            app,
            ["memory", "add", "note", f"from {cwd.name}", "-f", "src/main.py",
             "-p", str(repo), "--json"],
        )  # fmt: skip
        assert added.exit_code == 0, added.output
        assert json.loads(added.output)["anchors"][0]["path"] == "src/main.py"
    monkeypatch.chdir(repo / "src")  # a path that exists from here still wins
    added = runner.invoke(app, ["memory", "add", "note", "here", "-f", "main.py", "--json"])
    assert added.exit_code == 0, added.output
    assert json.loads(added.output)["anchors"][0]["path"] == "src/main.py"


def test_unexpected_error_is_a_short_message_not_a_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from bitroot.interfaces.cli import app as cli

    def boom() -> None:
        raise RuntimeError("kaput")

    monkeypatch.setattr(cli, "app", boom)
    monkeypatch.delenv("BITROOT_DEBUG", raising=False)
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert "RuntimeError: kaput" in err and "bitroot feedback" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("damage", ["garbage", "malformed"])
def test_a_damaged_database_gets_a_recovery_message(
    bitroot_home: Path, repo: Path, damage: str
) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["init", str(repo)]).exit_code == 0
    db = bitroot_home / "bitroot.db"
    for extra in ("-wal", "-shm"):
        (bitroot_home / f"bitroot.db{extra}").unlink(missing_ok=True)
    if damage == "garbage":
        db.write_bytes(b"not a database at all" * 10)
    else:
        data = bytearray(db.read_bytes())
        data[4096 : 4096 + 8192] = b"\xff" * 8192
        db.write_bytes(bytes(data))
    result = runner.invoke(app, ["status", str(repo)])
    assert result.exit_code == 1
    assert "damaged" in result.output and str(db) in result.output
    assert "bitroot setup" in result.output


def test_a_read_only_data_folder_is_explained(bitroot_home: Path, repo: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["init", str(repo)]).exit_code == 0
    files = [bitroot_home, *bitroot_home.iterdir()]
    for path in files:
        path.chmod(0o555 if path.is_dir() else 0o444)
    try:
        result = runner.invoke(app, ["index", str(repo)])
    finally:
        for path in files:
            path.chmod(0o755 if path.is_dir() else 0o644)
    assert result.exit_code == 1
    assert "cannot write" in result.output and str(bitroot_home) in result.output


def test_status_of_a_missing_path_says_it_does_not_exist(
    bitroot_home: Path, tmp_path: Path
) -> None:
    result = CliRunner().invoke(app, ["status", str(tmp_path / "no" / "such")])
    assert result.exit_code == 1
    assert "does not exist" in result.output and "bitroot init" not in result.output


def test_bare_bitroot_says_where_to_start_and_summaries_are_whole() -> None:
    from typer.testing import CliRunner

    from bitroot.interfaces.cli.app import app

    raw = CliRunner().invoke(app, []).output
    out = " ".join(raw.replace("│", " ").split())  # undo the 80-column wrapping
    assert "Start here: `bitroot setup`" in out and "`bitroot doctor`" in out
    assert "import its written rules and connect your coding agent." in out
