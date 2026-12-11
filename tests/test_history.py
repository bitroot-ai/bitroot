"""Context history: recorded briefings, ratings, quality summaries and sessions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import InvalidInputError, QueryNotFoundError
from bitroot.domain.history import Interface, Rating
from bitroot.interfaces.api.app import build_app
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services import history as history_module

NO_GIT = ScanOptions(use_git=False)


@pytest.fixture
def indexed(core: Core, repo: Path) -> Path:
    (repo / "src" / "billing.py").write_text(
        "def charge_card(amount):\n    '''Charge the customer's card.'''\n    return amount\n"
    )
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    return repo


def test_briefings_are_recorded_with_references(core: Core, indexed: Path) -> None:
    package = core.brief(indexed, "charge the card", Interface.CLI)
    assert package.query_id is not None
    query = core.history.get(indexed, package.query_id[:10])
    assert query.task == "charge the card"
    assert query.interface is Interface.CLI
    assert any(ref.startswith("src/billing.py::charge_card") for ref in query.items.code)
    assert query.index_run_id is not None
    assert query.rating is None
    # References only: no file contents are stored.
    row = core._conn.execute("SELECT items_json FROM context_queries").fetchone()[0]
    assert "return amount" not in row


def test_rating_and_quality(core: Core, indexed: Path) -> None:
    ids = [core.brief(indexed, f"charge card {i}", Interface.API).query_id for i in range(3)]
    assert all(ids)
    core.history.rate(indexed, ids[0] or "", Rating.USEFUL, "me")
    core.history.rate(indexed, ids[1] or "", Rating.NOT_USEFUL, "me", "missed the API layer")
    rated = core.history.rate(indexed, ids[1] or "", Rating.PARTLY, "me")  # replaces
    assert rated.rating is Rating.PARTLY and rated.rating_note is None
    q = core.history.quality(indexed)
    assert (q.queries, q.rated) == (3, 2)
    assert q.ratings == {"useful": 1, "partly": 1, "not_useful": 0}
    assert q.useful_share == 0.5
    assert q.by_interface == {"api": 3}
    with pytest.raises(InvalidInputError):
        core.history.rate(indexed, ids[2] or "", Rating.USEFUL, "  ")
    with pytest.raises(QueryNotFoundError):
        core.history.rate(indexed, "nope", Rating.USEFUL, "me")


def test_pruning_keeps_rated_queries(
    core: Core, indexed: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(history_module, "KEEP_UNRATED", 2)
    first = core.brief(indexed, "charge card first", Interface.CLI).query_id or ""
    core.history.rate(indexed, first, Rating.USEFUL, "me")
    for i in range(4):
        core.brief(indexed, f"charge card {i}", Interface.CLI)
    tasks = [q.task for q in core.history.queries(indexed, 50)]
    assert "charge card first" in tasks  # rated: kept
    assert len(tasks) == 3  # 2 newest unrated + the rated one


def test_history_can_be_turned_off(bitroot_home: Path, repo: Path) -> None:
    with Core.open(Settings(home=bitroot_home, record_history=False)) as core:
        core.projects.init_project(repo)
        core.index.index_project(repo, NO_GIT)
        assert core.brief(repo, "print greeting", Interface.CLI).query_id is None
        assert core.history.start_session(Interface.MCP) is None
        assert core.history.queries(repo) == []
    assert Settings.from_env({"BITROOT_HISTORY": "off"}).record_history is False
    assert Settings.from_env({}).record_history is True


def test_sessions(core: Core) -> None:
    session = core.history.start_session(Interface.MCP, None, None, writes_allowed=True)
    assert session is not None
    core.history.touch_session(session.id, "claude-code", "2.1")
    core.history.touch_session(session.id, "other-name")  # first name sticks
    core.history.end_session(session.id)
    [found] = core.history.sessions()
    assert (found.client_name, found.client_version, found.tool_calls) == ("claude-code", "2.1", 2)
    assert found.writes_allowed and found.ended_at is not None


def test_cli_history(bitroot_home: Path, indexed: Path) -> None:
    runner = CliRunner()
    out = runner.invoke(app, ["context", "charge the card", "-p", str(indexed)])
    assert out.exit_code == 0 and "Context id" in out.output
    listed = json.loads(runner.invoke(app, ["history", "-p", str(indexed), "--json"]).output)
    qid = listed["queries"][0]["id"]
    rated = runner.invoke(app, ["history", "rate", qid[:8], "useful", "-p", str(indexed)])
    assert rated.exit_code == 0, rated.output
    quality = runner.invoke(app, ["history", "quality", "-p", str(indexed)])
    assert "useful 1" in quality.output


def test_api_history(bitroot_home: Path, indexed: Path) -> None:
    token = "t" * 43
    client = TestClient(
        build_app(Settings(home=bitroot_home), token),
        base_url="http://localhost:8765",
        headers={"Authorization": f"Bearer {token}"},
    )
    with client:
        pid = client.get("/v1/projects").json()[0]["id"]
        package = client.post(f"/v1/projects/{pid}/context", json={"task": "charge card"}).json()
        qid = package["query_id"]
        r = client.post(
            f"/v1/projects/{pid}/context-queries/{qid}/rating",
            json={"rating": "partly", "by": "me", "note": "no tests"},
        )
        assert r.status_code == 200 and r.json()["rating"] == "partly"
        assert client.get(f"/v1/projects/{pid}/context-queries").json()[0]["id"] == qid
        assert client.get(f"/v1/projects/{pid}/context-quality").json()["rated"] == 1
        bad = client.post(
            f"/v1/projects/{pid}/context-queries/zzz/rating", json={"rating": "useful", "by": "x"}
        )
        assert bad.status_code == 404
        client.post(
            f"/v1/projects/{pid}/context",
            json={"task": "charge card"},
            params={"format": "markdown", "record": "false"},
        )
        assert client.get(f"/v1/projects/{pid}/context-quality").json()["queries"] == 1


def test_credentials_in_a_task_are_not_stored(core: Core, indexed: Path) -> None:
    token = "ghp_" + "A" * 36
    package = core.brief(indexed, f"charge the card with {token}", Interface.CLI)
    assert package.query_id is not None
    query = core.history.get(indexed, package.query_id[:10])
    assert token not in query.task
    assert query.task.startswith("charge the card with [redacted")
