"""Observed knowledge (ADR 0063): build-file commands and fix commits, as suggestions."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.memory import (
    EvidenceKind,
    MemoryKind,
    RecordingMode,
    SourceType,
    SuggestionStatus,
)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def commit(root: Path, message: str, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


@pytest.fixture
def core(tmp_path: Path) -> Core:
    c = Core.open(Settings(home=tmp_path / "home"))
    yield c  # type: ignore[misc]
    c.close()


@pytest.fixture
def repo(tmp_path: Path, core: Core) -> Path:
    root = tmp_path / "shop"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "dev@example.com")
    git(root, "config", "user.name", "Dev")
    scripts = {"test": "vitest", "lint": "eslint .", "dev": "vite"}
    commit(root, "Add the shop", {
        "package.json": json.dumps({"scripts": scripts}),
        "pnpm-lock.yaml": "lockfileVersion: 9\n",
        "pyproject.toml": "[tool.ruff]\nline-length = 100\n[tool.mypy]\nstrict = true\n",
        "uv.lock": "",
        "Makefile": "test:\n\tpytest\nlint:\n\truff check .\nX := 1\n",
        "src/price.py": "def price(a):\n    return a\n",
        "src/tax.py": "def tax(a):\n    return a\n",
    })  # fmt: skip
    rounded = {"src/price.py": "def price(a):\n    return round(a)\n"}
    commit(root, "Fix rounding of negative prices", rounded)
    commit(root, "Add a tax table", {"src/tax.py": "def tax(a):\n    return a * 2\n"})
    core.projects.init_project(root)
    core.index.index_project(root)
    return root


def test_observes_commands_and_fix_commits_as_pending_system_suggestions(
    core: Core, repo: Path
) -> None:
    core.memory_review.set_policy(repo, RecordingMode.RECORD, "ada")  # must not apply
    report = core.memory_observe.observe(repo)
    assert report.skipped == []
    pending = {s.title: s for s in core.memory_review.list_suggestions(repo)}
    assert set(pending) == set(report.suggested)
    assert core.memory.list_memories(repo) == []
    for s in pending.values():
        assert s.provenance.source_type is SourceType.SYSTEM and s.provenance.author == "bitroot"
        assert s.status is SuggestionStatus.PENDING and s.tags == ["observed"]

    npm = pending["Check changes with the commands in package.json"]
    assert "`pnpm test`" in npm.body and "`pnpm run lint`" in npm.body
    assert "dev" not in npm.body
    assert [a.path for a in npm.anchors] == ["package.json"]
    py = pending["Check changes with the commands in pyproject.toml"]
    assert "`uv run ruff check .`" in py.body and "`uv run mypy`" in py.body

    fix = pending["Fix rounding of negative prices"]
    assert fix.kind is MemoryKind.FIX
    assert [a.path for a in fix.anchors] == ["src/price.py"]
    assert [e.kind for e in fix.evidence] == [EvidenceKind.COMMIT]
    assert "Add a tax table" not in pending


def test_observing_again_suggests_nothing_new_even_after_a_rejection(
    core: Core, repo: Path
) -> None:
    first = core.memory_observe.observe(repo)
    fix = next(s for s in core.memory_review.list_suggestions(repo) if s.kind is MemoryKind.FIX)
    core.memory_review.reject(repo, fix.id, "ada", "no lesson here")
    again = core.memory_observe.observe(repo)
    assert again.suggested == [] and again.already == len(first.suggested)


def test_dry_run_changes_nothing(core: Core, repo: Path) -> None:
    report = core.memory_observe.observe(repo, dry_run=True)
    assert report.suggested and core.memory_review.list_suggestions(repo) == []


def test_make_targets_are_observed(core: Core, repo: Path) -> None:
    core.memory_observe.observe(repo)
    (make,) = [s for s in core.memory_review.list_suggestions(repo) if "Makefile" in s.title]
    assert "`make test`" in make.body and "`make lint`" in make.body and "X" not in make.body


def test_review_comments_that_read_like_guidance_become_suggestions(core: Core, repo: Path) -> None:
    from bitroot.services.review_comments import parse_comments

    raw = [
        {"path": "src/price.py", "user": {"login": "maya"}, "html_url": "https://x/1",
         "body": "Always round prices with the money helper. Floats drift."},
        {"path": "src/price.py", "user": {"login": "maya"}, "html_url": "https://x/2",
         "body": "lgtm, thanks for doing this so quickly!"},
        {"path": "src/tax.py", "user": {"login": "dependabot[bot]"}, "html_url": "https://x/3",
         "body": "You should never bump this without a changelog entry."},
        {"path": "not/indexed.py", "user": {"login": "maya"}, "html_url": "https://x/4",
         "body": "Don't import the database layer from the views."},
        {"path": "src/tax.py", "user": {"login": "li"}, "html_url": "https://x/5",
         "body": "Why is this doubled here?"},
    ]  # fmt: skip
    report = core.memory_observe.observe(repo, reviews=parse_comments(raw, 7))
    assert "Always round prices with the money helper" in report.suggested
    assert len([t for t in report.suggested if "lgtm" in t or "never bump" in t]) == 0
    s = {x.title: x for x in core.memory_review.list_suggestions(repo)}[
        "Always round prices with the money helper"
    ]
    assert s.kind is MemoryKind.CONVENTION and s.status is SuggestionStatus.PENDING
    assert [a.path for a in s.anchors] == ["src/price.py"]
    assert [(e.kind, e.ref) for e in s.evidence] == [(EvidenceKind.URL, "https://x/1")]
    assert "pull request #7" in s.body
    assert core.memory.list_memories(repo) == []
    again = core.memory_observe.observe(repo, reviews=parse_comments(raw, 7))
    assert "Always round prices with the money helper" not in again.suggested


def test_fix_commits_that_change_only_docs_are_not_suggested(core: Core, repo: Path) -> None:
    commit(repo, "Fix the wording of the release plan", {"docs/PLAN.md": "# Plan\n\nBetter.\n"})
    core.index.index_project(repo)
    report = core.memory_observe.observe(repo, dry_run=True)
    assert "Fix the wording of the release plan" not in report.suggested
    assert "Fix rounding of negative prices" in report.suggested
