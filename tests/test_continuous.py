"""Continuous intelligence: the background indexer, async indexing over the API, and
``bitroot watch``."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bitroot.config import Settings
from bitroot.continuous import Activity, BackgroundIndexer, ProjectActivity
from bitroot.core import Core
from bitroot.interfaces.api.app import build_app

TOKEN = "t" * 43


def eventually(check: Callable[[], bool], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("condition not reached in time")
        time.sleep(0.05)


def age(path: Path, seconds: float = 10.0) -> None:
    """Backdate a file so it falls outside the scanner's racy window and is trusted."""
    t = time.time() - seconds
    os.utime(path, (t, t))


@pytest.fixture
def registered(core: Core, repo: Path) -> str:
    age(repo / "src" / "main.py")
    return core.projects.init_project(repo).project.id


def make_indexer(home: Path, **kwargs: object) -> BackgroundIndexer:
    settings = Settings(home=home)
    return BackgroundIndexer(lambda: Core.open(settings), **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def events() -> list[ProjectActivity]:
    return []


@pytest.fixture
def watcher(
    bitroot_home: Path, registered: str, events: list[ProjectActivity]
) -> Iterator[BackgroundIndexer]:
    indexer = make_indexer(bitroot_home, watch=True, interval=0.05, listener=events.append)
    indexer.start()
    yield indexer
    indexer.stop()


def test_explicit_request_runs_and_can_be_awaited(bitroot_home: Path, registered: str) -> None:
    indexer = make_indexer(bitroot_home)
    indexer.start()
    try:
        queued = indexer.request(registered)
        assert queued.state is Activity.QUEUED
        done = indexer.wait(registered, timeout=10)
        assert done.state is Activity.IDLE and done.last_error is None
        assert done.last_run is not None and done.last_run.changes is not None
        assert done.last_run.changes.added == 1
        # Without watching, nothing else happens.
        time.sleep(0.2)
        assert indexer.activity()[registered].last_run == done.last_run
    finally:
        indexer.stop()


def test_repeated_requests_are_coalesced(bitroot_home: Path, registered: str) -> None:
    indexer = make_indexer(bitroot_home)  # not started: requests just queue
    indexer.request(registered)
    indexer.request(registered)
    assert indexer._queue == [registered]


def test_watching_indexes_new_projects_then_follows_edits(
    watcher: BackgroundIndexer, registered: str, repo: Path, events: list[ProjectActivity]
) -> None:
    eventually(lambda: len(events) == 1)  # never indexed: the first check indexes it
    first = events[0].last_run
    assert first is not None and first.changes is not None and first.changes.added == 1

    # Many quiet checks record nothing.
    checked = watcher.activity()[registered].last_checked_at
    eventually(lambda: watcher.activity()[registered].last_checked_at != checked)
    time.sleep(0.3)
    assert len(events) == 1

    new = repo / "src" / "util.py"
    new.write_text("def helper():\n    return 1\n")
    age(new)
    eventually(lambda: len(events) == 2)
    second = events[1].last_run
    assert second is not None and second.changes is not None
    assert (second.changes.added, second.changes.modified) == (1, 0)


def test_errors_are_reported_once_and_the_watcher_survives(
    watcher: BackgroundIndexer, registered: str, repo: Path, events: list[ProjectActivity]
) -> None:
    eventually(lambda: len(events) == 1)
    hidden = repo.with_name("moved-away")
    repo.rename(hidden)  # like an unmounted drive
    try:
        eventually(lambda: watcher.activity()[registered].last_error is not None)
        time.sleep(0.3)  # several more failing checks
        failures = [e for e in events if e.last_error]
        assert len(failures) == 1
        assert failures[0].last_error is not None
        assert failures[0].last_error.startswith("invalid_path")
    finally:
        hidden.rename(repo)
    eventually(lambda: watcher.activity()[registered].last_error is None)


def test_only_selected_projects_are_watched(
    bitroot_home: Path, core: Core, registered: str, tmp_path: Path
) -> None:
    other = tmp_path / "other"
    other.mkdir()
    (other / "a.py").write_text("x = 1\n")
    other_id = core.projects.init_project(other).project.id
    indexer = make_indexer(bitroot_home, watch=True, interval=0.05, projects={registered})
    indexer.start()
    try:
        eventually(lambda: registered in indexer.activity())
        time.sleep(0.2)
        assert other_id not in indexer.activity()
    finally:
        indexer.stop()


def test_interval_must_be_positive(bitroot_home: Path) -> None:
    with pytest.raises(ValueError):
        make_indexer(bitroot_home, interval=0)


# -- API --------------------------------------------------------------------------------


@pytest.fixture
def client(bitroot_home: Path) -> Iterator[TestClient]:
    app = build_app(Settings(home=bitroot_home), TOKEN)
    with TestClient(
        app, base_url="http://localhost:8765", headers={"Authorization": f"Bearer {TOKEN}"}
    ) as c:
        yield c


def test_index_endpoint_queues_and_activity_reports(client: TestClient, repo: Path) -> None:
    project_id = client.post("/v1/projects", json={"path": str(repo)}).json()["project"]["id"]
    r = client.post(f"/v1/projects/{project_id}/index")
    assert r.status_code == 202
    assert r.json()["state"] in {"queued", "indexing", "idle"}

    def finished() -> bool:
        a = client.get("/v1/activity").json()
        p = a["projects"].get(project_id, {})
        return p.get("state") == "idle" and p.get("last_run") is not None

    eventually(finished)
    a = client.get("/v1/activity").json()
    assert a["watching"] is False
    assert a["projects"][project_id]["last_run"]["status"] == "succeeded"
    # Reads work and see the result.
    assert client.get(f"/v1/projects/{project_id}").json()["file_count"] == 1


def test_index_wait_reports_failures_as_errors(client: TestClient, repo: Path) -> None:
    project_id = client.post("/v1/projects", json={"path": str(repo)}).json()["project"]["id"]
    hidden = repo.with_name("gone")
    repo.rename(hidden)
    try:
        r = client.post(f"/v1/projects/{project_id}/index", params={"wait": True})
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_path"
    finally:
        hidden.rename(repo)


def test_index_unknown_project_is_404(client: TestClient) -> None:
    assert client.post("/v1/projects/nope/index").status_code == 404


def test_activity_needs_the_token(client: TestClient) -> None:
    r = client.get("/v1/activity", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_serve_watch_flag_starts_watching(bitroot_home: Path, repo: Path) -> None:
    with Core.open(Settings(home=bitroot_home)) as core:
        project_id = core.projects.init_project(repo).project.id
    app = build_app(Settings(home=bitroot_home), TOKEN, watch=True, interval=0.05)
    with TestClient(
        app, base_url="http://localhost:8765", headers={"Authorization": f"Bearer {TOKEN}"}
    ) as c:
        eventually(
            lambda: (
                c.get("/v1/activity").json()["projects"].get(project_id, {}).get("last_run")
                is not None
            )
        )
        assert c.get("/v1/activity").json()["watching"] is True


# -- CLI --------------------------------------------------------------------------------


def test_watch_command_needs_a_project(bitroot_home: Path, tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from bitroot.interfaces.cli.app import app

    result = CliRunner().invoke(app, ["watch", "--all"])
    assert result.exit_code == 1
    assert "No projects to watch" in result.output
