"""Run provenance (revision, owner), interrupted-run recovery, file roles and
`bitroot doctor`."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.memory import MemoryKind, Provenance, SourceType
from bitroot.domain.models import IndexRun, IndexRunStatus, new_id, utc_now
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.scanner.roles import FileRole, file_role
from bitroot.services.doctor import Health
from bitroot.services.memory import NewMemory

NO_GIT = ScanOptions(use_git=False)


@pytest.mark.parametrize(
    ("path", "language", "role"),
    [
        ("src/app.py", "python", FileRole.SOURCE),
        ("web/Button.tsx", "typescript", FileRole.SOURCE),
        ("tests/test_app.py", "python", FileRole.TEST),
        ("web/Button.test.tsx", "typescript", FileRole.TEST),
        ("README.md", "markdown", FileRole.DOCS),
        ("LICENSE", None, FileRole.DOCS),
        ("docs/index.html", "html", FileRole.DOCS),
        ("docs/conf.py", "python", FileRole.SOURCE),  # code in docs/ is still code
        ("package.json", "json", FileRole.CONFIG),
        ("vite.config.ts", "typescript", FileRole.CONFIG),
        (".eslintrc.js", "javascript", FileRole.CONFIG),
        (".gitignore", None, FileRole.CONFIG),
        (".github/workflows/ci.yml", "yaml", FileRole.CONFIG),
        ("Dockerfile", "dockerfile", FileRole.CONFIG),
        ("assets/blob.xyz", None, FileRole.OTHER),
    ],
)
def test_file_roles(path: str, language: str | None, role: FileRole) -> None:
    assert file_role(path, language) is role


def test_status_counts_roles(core: Core, repo: Path) -> None:
    (repo / "README.md").write_text("# hi\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_main.py").write_text("def test_x():\n    pass\n")
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    assert core.index.get_status(repo).roles == {"source": 1, "docs": 1, "test": 1}


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_runs_record_the_git_revision(core: Core, repo: Path) -> None:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-q")
    core.projects.init_project(repo)
    assert core.index.index_project(repo).revision is None  # no commits yet
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "x")
    run = core.index.index_project(repo, full=True)
    assert run.revision == git("rev-parse", "HEAD")
    assert run.owner_pid is not None
    assert core.index.index_project(repo, NO_GIT).revision is None  # not scanned via git


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def _running(core: Core, repo: Path, pid: int) -> IndexRun:
    project = core.projects.find_project(repo)
    run = IndexRun(
        id=new_id(),
        project_id=project.id,
        status=IndexRunStatus.RUNNING,
        started_at=utc_now(),
        scanner_version=1,
        owner_pid=pid,
    )
    core.index._runs.save(run)
    return run


def test_interrupted_runs_are_recovered(core: Core, repo: Path) -> None:
    import os

    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    dead = _running(core, repo, _dead_pid())
    ours = _running(core, repo, os.getpid())  # another thread of this process may own it

    status = core.index.get_status(repo)
    runs = {r.id: r for r in core.index._runs.running(status.project.id)}
    assert dead.id not in runs and ours.id in runs
    recovered = core._conn.execute(
        "SELECT status, error FROM index_runs WHERE id = ?", (dead.id,)
    ).fetchone()
    assert recovered["status"] == "failed"
    assert recovered["error"].startswith("interrupted")
    # The index itself is untouched: the last finished run still describes it.
    assert status.last_successful_run is not None
    assert status.file_count == 1


def test_doctor_finds_and_repairs_derived_data(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    assert core.doctor.check(repo).health is Health.WARNING  # never indexed
    core.index.index_project(repo, NO_GIT)
    memory = core.memory.add(
        repo,
        NewMemory(MemoryKind.NOTE, "Keep it", "body", Provenance(SourceType.HUMAN, "me")),
    )
    report = core.doctor.check(repo)
    assert report.health is Health.OK, report.findings

    # Break derived data the way a crash or an old version could leave it.
    core._conn.execute("DELETE FROM file_words")
    core._conn.execute("DELETE FROM search_docs WHERE kind = 'file'")
    _running(core, repo, _dead_pid())
    report = core.doctor.check(repo)
    by_check = {f.check: f for f in report.findings}
    assert by_check["file words"].health is Health.WARNING
    assert by_check["search documents"].health is Health.PROBLEM
    assert by_check["interrupted runs"].health is Health.WARNING
    assert report.health is Health.PROBLEM

    fixed = core.doctor.check(repo, repair=True)
    assert fixed.repaired
    assert fixed.health is Health.OK, fixed.findings
    # Repair never touches engineering memory.
    assert core.memory.get(repo, memory.id).memory.title == "Keep it"


def test_doctor_reports_an_unmounted_repository(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo, NO_GIT)
    moved = repo.with_name("elsewhere")
    repo.rename(moved)  # like an unmounted drive: the registered path is gone
    try:
        report = core.doctor.check(repo, repair=True)
    finally:
        moved.rename(repo)
    assert report.health is Health.PROBLEM
    assert report.repaired == []  # nothing is re-indexed against a missing tree
    assert [f.check for f in report.findings] == ["database", "repository"]


def test_doctor_cli(bitroot_home: Path, repo: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(app, ["init", str(repo)]).exit_code == 0
    assert runner.invoke(app, ["index", str(repo)]).exit_code == 0
    ok = runner.invoke(app, ["doctor", str(repo)])
    assert ok.exit_code == 0, ok.output
    assert "database" in ok.output
    with Core.open() as core:
        core._conn.execute("DELETE FROM search_docs WHERE kind = 'file'")
    bad = runner.invoke(app, ["doctor", str(repo)])
    assert bad.exit_code == 1
    assert "--repair" in bad.output
    fixed = runner.invoke(app, ["doctor", str(repo), "--repair", "--json"])
    assert fixed.exit_code == 0, fixed.output
