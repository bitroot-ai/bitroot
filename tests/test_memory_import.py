"""Importing instruction files and ADRs already in a repository (ADR 0021)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.memory import Confidence, MemoryKind, MemoryStatus, SourceType
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services.memory_import import MemoryImportService, split_sections
from bitroot.storage.memory import MemoryFilter

NO_GIT = ScanOptions(use_git=False)

AGENTS = """\
# Shop

Python 3.12 service for checkout.

## Testing

Run `uv run pytest` before every commit.

```bash
# not a heading
uv run pytest -q
```

## Style

Prices are integers in cents.
"""

ADR_OK = "# ADR 0001: Store prices in cents\n\n- Status: Accepted\n\nFloats lose cents.\n"
ADR_OLD = "# ADR 0002: Store prices as floats\n\n- **Status:** Superseded by 0001\n"


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "docs" / "adr").mkdir(parents=True)
    (root / "AGENTS.md").write_text(AGENTS)
    (root / "docs" / "adr" / "0001-cents.md").write_text(ADR_OK)
    (root / "docs" / "adr" / "0002-floats.md").write_text(ADR_OLD)
    (root / "app.py").write_text("def price():\n    return 1\n")
    return root


@pytest.fixture
def core(tmp_path: Path, repo: Path) -> Core:
    c = Core.open(Settings(home=tmp_path / "home"))
    c.projects.init_project(repo)
    c.index.index_project(repo, NO_GIT)
    yield c  # type: ignore[misc]
    c.close()


def digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(root)).encode() + p.read_bytes())
    return h.hexdigest()


def imported(core: Core, repo: Path) -> dict[str, object]:
    return {m.title: m for m in core.memory.list_memories(repo, MemoryFilter(tags=["imported"]))}


def test_split_sections_ignores_headings_inside_code_fences() -> None:
    sections = split_sections("AGENTS.md", AGENTS)
    assert [s.key for s in sections] == ["shop", "testing", "style"]
    assert "# not a heading" in sections[1].body


def test_import_reads_files_labels_them_and_never_writes(core: Core, repo: Path) -> None:
    before = digest(repo)
    report = core.memory_import.run(repo)
    assert digest(repo) == before
    assert report.files == ["AGENTS.md", "docs/adr/0001-cents.md", "docs/adr/0002-floats.md"]
    assert any("0002-floats.md: superseded" in s for s in report.skipped)
    memories = imported(core, repo)
    assert set(memories) == {
        "AGENTS.md: Shop",
        "AGENTS.md: Testing",
        "AGENTS.md: Style",
        "ADR 0001: Store prices in cents",
    }
    testing = memories["AGENTS.md: Testing"]
    assert testing.kind is MemoryKind.INSTRUCTION  # type: ignore[attr-defined]
    assert testing.confidence is Confidence.ASSERTED  # type: ignore[attr-defined]
    assert testing.provenance.source_type is SourceType.SYSTEM  # type: ignore[attr-defined]
    assert testing.provenance.source_ref == "import:AGENTS.md#testing"  # type: ignore[attr-defined]
    assert [a.path for a in testing.anchors] == ["AGENTS.md"]  # type: ignore[attr-defined]
    adr = memories["ADR 0001: Store prices in cents"]
    assert adr.kind is MemoryKind.DECISION  # type: ignore[attr-defined]


def test_reimport_is_idempotent_and_follows_edits(core: Core, repo: Path) -> None:
    core.memory_import.run(repo)
    again = core.memory_import.run(repo)
    assert (again.added, again.updated, again.retracted, again.unchanged) == ([], [], [], 4)

    (repo / "AGENTS.md").write_text(
        AGENTS.replace("integers in cents", "integers in cents, never floats")
        .replace("## Testing\n\nRun `uv run pytest` before every commit.\n", "")
        .replace("```bash\n# not a heading\nuv run pytest -q\n```\n", "")
    )
    core.index.refresh(repo)
    preview = core.memory_import.run(repo, dry_run=True)
    assert preview.updated == ["AGENTS.md: Style"]
    assert preview.retracted == ["AGENTS.md: Testing"]
    assert "AGENTS.md: Testing" in imported(core, repo)  # dry run changed nothing

    core.memory_import.run(repo)
    memories = imported(core, repo)
    assert "AGENTS.md: Testing" not in memories
    assert "never floats" in memories["AGENTS.md: Style"].body  # type: ignore[attr-defined]
    old = core.memory.list_memories(
        repo, MemoryFilter(statuses=[MemoryStatus.SUPERSEDED, MemoryStatus.RETRACTED])
    )
    assert {m.status for m in old} == {MemoryStatus.SUPERSEDED, MemoryStatus.RETRACTED}


def test_imported_memories_reach_context_packages(core: Core, repo: Path) -> None:
    core.memory_import.run(repo)
    package = core.search.context(repo, "prices in cents")
    assert any("cents" in m.memory.title for m in package.memories)


def test_cli_import(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BITROOT_HOME", str(tmp_path / "cli-home"))
    monkeypatch.chdir(repo)
    runner = CliRunner()
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["index"]).exit_code == 0
    out = runner.invoke(app, ["memory", "import", "--dry-run"])
    assert out.exit_code == 0, out.output
    assert "Would import: 4 new" in out.output
    data = json.loads(runner.invoke(app, ["memory", "import", "--json"]).output)
    assert len(data["added"]) == 4 and data["dry_run"] is False


def test_emphasised_sections_are_imported_as_high_severity() -> None:
    from bitroot.services.memory_import import is_emphasised

    assert is_emphasised("Secrets", "NEVER commit .env files.")
    assert is_emphasised("Security", "Check roles on every endpoint.")
    assert is_emphasised("Rules", "severity: high. Sign every release.")
    assert not is_emphasised("Style", "Never use tabs; we never do.")


# -- sections that name code, and sections about every change (ADR 0048) ---------------


RULES = """\
## Tests

Every change comes with a test that fails without it.

## Pricing

Prices in `app.py` are integers in cents. See also `docs/missing.py`.

## Docker

Docker images are pinned by digest.
"""


def test_sections_are_anchored_to_the_project_files_they_name(core: Core, repo: Path) -> None:
    (repo / "CLAUDE.md").write_text(RULES)
    core.index.refresh(repo)
    core.memory_import.run(repo)
    memories = imported(core, repo)
    pricing = memories["CLAUDE.md: Pricing"]
    assert [a.path for a in pricing.anchors] == ["CLAUDE.md", "app.py"]  # type: ignore[attr-defined]
    assert [a.path for a in memories["CLAUDE.md: Tests"].anchors] == ["CLAUDE.md"]  # type: ignore[attr-defined]
    again = core.memory_import.run(repo)
    assert (again.added, again.updated) == ([], [])  # anchors unchanged: nothing superseded


def test_an_imported_rule_about_every_change_reaches_every_briefing(core: Core, repo: Path) -> None:
    """Before ADR 0048 an imported section was anchored to CLAUDE.md, which counted as
    product code, so "every change comes with a test" never had its slot."""
    (repo / "CLAUDE.md").write_text(RULES)
    core.index.refresh(repo)
    core.memory_import.run(repo)
    reasons = {
        m.memory.title: m.reason
        for m in core.search.context(repo, "show the price with tax added").memories
    }
    assert reasons["CLAUDE.md: Tests"] == "applies to changes in general"
    assert reasons.get("CLAUDE.md: Pricing") != "applies to changes in general"
    assert "CLAUDE.md: Docker" not in reasons  # about container changes only
    docker = core.search.context(repo, "run the service in a container").memories
    assert ("CLAUDE.md: Docker", "applies to container changes") in [
        (m.memory.title, m.reason) for m in docker
    ]


def test_sections_imported_before_this_change_gain_their_code_anchors(
    core: Core, repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A re-import supersedes a section stored with its rules file as its only anchor
    (0.1.0b2 and earlier), and leaves the others alone."""
    (repo / "CLAUDE.md").write_text(RULES)
    core.index.refresh(repo)
    with monkeypatch.context() as patch:
        patch.setattr(MemoryImportService, "_named_files", lambda *_: [])
        core.memory_import.run(repo)
    assert [a.path for a in imported(core, repo)["CLAUDE.md: Pricing"].anchors] == ["CLAUDE.md"]  # type: ignore[attr-defined]
    report = core.memory_import.run(repo)
    assert report.updated == ["CLAUDE.md: Pricing"]
    pricing = imported(core, repo)["CLAUDE.md: Pricing"]
    assert [a.path for a in pricing.anchors] == ["CLAUDE.md", "app.py"]  # type: ignore[attr-defined]
