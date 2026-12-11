"""Git history (ADR 0019): incremental ingestion, rewrites, per-file history, co-change."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.interfaces.cli.app import app
from bitroot.services import git_history as git_history_module

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(root: Path, message: str, **files: str) -> None:
    for key, text in files.items():
        rel = key.replace("__", "/")
        rel = rel[: rel.rindex("_")] + "." + rel[rel.rindex("_") + 1 :]
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "dev@example.com")
    git(root, "config", "user.name", "Dev")
    commit(root, "Add pricing", pricing__price_py="a=1\n", pricing__tax_py="t=1\n")
    commit(root, "Change tax rules", pricing__price_py="a=2\n", pricing__tax_py="t=2\n")
    commit(root, "Round prices", pricing__price_py="a=3\n", pricing__tax_py="t=3\n",
           README_md="x\n")  # fmt: skip
    commit(root, "Docs only", README_md="y\n")
    return root


@pytest.fixture
def core(tmp_path: Path) -> Core:
    c = Core.open(Settings(home=tmp_path / "home"))
    yield c  # type: ignore[misc]
    c.close()


def digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode() + p.read_bytes())
    return h.hexdigest()


def test_history_is_read_at_index_time_and_never_written(core: Core, repo: Path) -> None:
    before = digest(repo)
    core.projects.init_project(repo)
    core.index.index_project(repo)
    assert digest(repo) == before
    h = core.git_history.file_history(repo / "pricing/price.py")
    assert h.commits == 3
    assert [c.subject for c in h.recent] == ["Round prices", "Change tax rules", "Add pricing"]
    assert [(c.path, c.together, c.share) for c in h.co_changed] == [("pricing/tax.py", 3, 1.0)]
    assert h.state.head == git(repo, "rev-parse", "HEAD")
    readme = core.git_history.file_history(repo / "README.md")
    assert readme.co_changed == []  # one shared commit is not a pattern


def test_new_commits_are_added_incrementally(
    core: Core, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo)
    calls: list[str | None] = []
    real = git_history_module.GitRepository.commits

    def spy(self, head, exclude=None, limit=5000):  # type: ignore[no-untyped-def]
        calls.append(exclude)
        return real(self, head, exclude, limit)

    monkeypatch.setattr(git_history_module.GitRepository, "commits", spy)
    assert core.index.refresh(repo) is None
    assert calls == []  # HEAD did not move: git log is not run
    old_head = git(repo, "rev-parse", "HEAD")
    commit(repo, "Tax for EU", pricing__tax_py="t=4\n")
    core.index.refresh(repo)
    assert calls == [old_head]
    assert core.git_history.file_history(repo / "pricing/tax.py").commits == 4


def test_rewritten_history_replaces_the_stored_one(core: Core, repo: Path) -> None:
    core.projects.init_project(repo)
    core.index.index_project(repo)
    git(repo, "reset", "-q", "--hard", "HEAD~2")
    commit(repo, "Different line", pricing__price_py="z=1\n")
    core.index.refresh(repo)
    h = core.git_history.file_history(repo / "pricing/price.py")
    assert [c.subject for c in h.recent] == ["Different line", "Change tax rules", "Add pricing"]
    assert core.git_history.file_history(repo / "README.md").commits == 0


def test_limit_marks_history_truncated(
    core: Core, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bitroot.services.git_history import GitHistoryService
    from bitroot.storage.git_history import GitHistoryRepository

    core.projects.init_project(repo)
    project = core.projects.find_project(repo)
    service = GitHistoryService(
        core._conn, core.projects, GitHistoryRepository(core._conn), max_commits=2
    )
    service.sync(project, git(repo, "rev-parse", "HEAD"))
    h = service.file_history(repo / "pricing/price.py")
    assert h.state.truncated and h.state.commits == 2
    assert any("newest 2 commits" in n for n in h.notes)


def test_projects_outside_git_have_no_history(core: Core, tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "a.py").write_text("x=1\n")
    core.projects.init_project(plain)
    core.index.index_project(plain)
    h = core.git_history.file_history(plain / "a.py")
    assert h.commits == 0 and h.state.head is None
    assert "No git history stored" in h.notes[0]


def test_cli_log(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BITROOT_HOME", str(tmp_path / "cli-home"))
    monkeypatch.chdir(repo)
    runner = CliRunner()
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["index"]).exit_code == 0
    out = runner.invoke(app, ["log", "pricing/tax.py"])
    assert out.exit_code == 0, out.output
    assert "Change tax rules" in out.output and "pricing/price.py" in out.output
    data = json.loads(runner.invoke(app, ["log", "pricing/tax.py", "--json"]).output)
    assert data["commits"] == 3 and data["co_changed"][0]["path"] == "pricing/price.py"


def test_briefings_say_why_the_top_files_last_changed(core: Core, repo: Path) -> None:
    from bitroot.services.search import render_markdown

    (repo / "pricing" / "price.py").write_text("def round_price(amount):\n    return amount\n")
    commit(repo, "Round prices to cents", pricing__price_py=(repo / "pricing/price.py").read_text())
    core.projects.init_project(repo)
    core.index.index_project(repo)
    package = core.search.context(repo, "round price")
    assert package.recent_changes[0].path == "pricing/price.py"
    assert [c.subject for c in package.recent_changes[0].commits] == [
        "Round prices to cents",
        "Round prices",
    ]
    assert "## Recent changes (git)" in render_markdown(package)
    assert core.search.context(repo, "round price", max_history_files=0).recent_changes == []


def test_recently_active_files_rank_higher_and_as_of_hides_the_future(
    core: Core, repo: Path
) -> None:
    body = "def apply_discount(amount):\n    return amount\n"
    commit(repo, "Add discounts", shop__busy_py=body, shop__quiet_py=body)
    for i in range(4):
        commit(repo, f"Tune busy {i}", shop__busy_py=body + f"# {i}\n")
    core.projects.init_project(repo)
    core.index.index_project(repo)

    def order() -> list[str]:
        hits = core.search.search(repo, "apply discount", limit=5).hits
        return [h.path for h in hits if h.kind.value == "file"]

    core.search.activity_weight = 0
    neutral = order()
    core.search.activity_weight = 0.5
    assert order()[0] == "shop/busy.py"
    hit = next(
        h for h in core.search.search(repo, "apply discount").hits if h.path == "shop/busy.py"
    )
    assert any("recent commit" in a for a in hit.adjustments)
    shas = git(repo, "log", "--format=%H").splitlines()
    with core.search.history_as_of(shas[3]):  # just before the first "Tune busy" commit
        hits = {h.path: h for h in core.search.search(repo, "apply discount").hits}
        assert hits["shop/busy.py"].adjustments == hits["shop/quiet.py"].adjustments
    assert set(neutral) == {"shop/busy.py", "shop/quiet.py"}


def test_history_queries_start_from_the_few_rows_they_need(core: Core, repo: Path) -> None:
    """Activity and co-change must loop over the window's (or the file's) commits and
    look files up by key. The planner's own choice scanned every commit-file row of
    the project per query: 2 s per search on a 5,000-commit repository."""
    core.projects.init_project(repo)
    core.index.index_project(repo)
    project = core.projects.find_project(repo)
    history = core.search._git_history
    assert history is not None
    executed: list[str] = []
    core._conn.set_trace_callback(executed.append)
    try:
        assert history.activity(project.id, 300, 50) == {
            "pricing/price.py": 3, "pricing/tax.py": 3, "README.md": 2,
        }  # fmt: skip
        assert history.co_changed(project.id, "pricing/price.py", 50, 10) == [
            ("pricing/tax.py", 3), ("README.md", 1),
        ]  # fmt: skip
    finally:
        core._conn.set_trace_callback(None)
    queries = [q for q in executed if "git_commit_files" in q]
    assert len(queries) == 2
    for sql in queries:
        plan = [r[-1] for r in core._conn.execute(f"EXPLAIN QUERY PLAN {sql}")]
        # Walking the path index on the project alone means reading every row.
        assert not any(step.endswith("git_commit_files_by_path (project_id=?)") for step in plan), (
            plan
        )
