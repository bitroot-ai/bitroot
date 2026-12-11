from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import (
    InvalidInputError,
    InvalidStateError,
    MemoryNotFoundError,
)
from bitroot.domain.memory import (
    Confidence,
    FreshnessIssue,
    MemoryAction,
    MemoryKind,
    MemoryStatus,
    Provenance,
    SourceType,
)
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.storage.memory import MemoryFilter

NO_GIT = ScanOptions(use_git=False)
HUMAN = Provenance(SourceType.HUMAN, "ada")
AGENT = Provenance(SourceType.AGENT, "claude-code", "session-42")

SERVICE = """\
class PaymentService:
    def charge(self, amount):
        return amount * 100

    def refund(self, amount):
        return -amount
"""


@pytest.fixture
def project(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "billing").mkdir(parents=True)
    (root / "billing" / "service.py").write_text(SERVICE)
    (root / "README.md").write_text("# shop\n")
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    return root


def new(title: str = "Charge in cents", **kwargs: object) -> NewMemory:
    defaults: dict[str, object] = {
        "kind": MemoryKind.DECISION,
        "body": "Because.",
        "provenance": HUMAN,
    }
    defaults.update(kwargs)
    return NewMemory(title=title, **defaults)  # type: ignore[arg-type]


def reindex(core: Core, root: Path) -> None:
    core.index.index_project(root, NO_GIT)


def issues(core: Core, root: Path, memory_id: str) -> list[FreshnessIssue]:
    freshness = core.memory.get(root, memory_id).memory.freshness
    assert freshness is not None
    return [f.issue for f in freshness.findings]


# -- recording -------------------------------------------------------------------


def test_add_records_provenance_and_defaults(core: Core, project: Path) -> None:
    memory = core.memory.add(project, new(tags=["Billing", " billing ", "money"]))
    assert memory.status is MemoryStatus.ACTIVE
    assert memory.confidence is Confidence.VERIFIED  # human default
    assert memory.last_verified_at == memory.created_at
    assert memory.tags == ["billing", "money"]
    assert memory.provenance == HUMAN
    assert memory.freshness is not None and not memory.freshness.needs_review

    detail = core.memory.get(project, memory.id)
    assert [(e.action, e.actor) for e in detail.events] == [(MemoryAction.CREATED, "ada")]


@pytest.mark.parametrize(
    ("provenance", "expected"),
    [
        (AGENT, Confidence.ASSERTED),
        (Provenance(SourceType.SYSTEM, "bitroot"), Confidence.INFERRED),
    ],
)
def test_non_human_memories_are_never_verified_by_default(
    core: Core, project: Path, provenance: Provenance, expected: Confidence
) -> None:
    memory = core.memory.add(project, new(provenance=provenance))
    assert memory.confidence is expected
    assert memory.last_verified_at is None


def test_add_validates_input(core: Core, project: Path) -> None:
    with pytest.raises(InvalidInputError, match="title"):
        core.memory.add(project, new(title="   "))
    with pytest.raises(InvalidInputError, match="200"):
        core.memory.add(project, new(title="x" * 201))
    with pytest.raises(InvalidInputError, match="author"):
        core.memory.add(project, new(provenance=Provenance(SourceType.HUMAN, " ")))


def test_anchor_validation(core: Core, project: Path, tmp_path: Path) -> None:
    service = project / "billing" / "service.py"
    with pytest.raises(InvalidInputError, match=r"No symbol 'PaymentService\.nope'"):
        core.memory.add(project, new(anchors=[AnchorSpec(service, "PaymentService.nope")]))
    with pytest.raises(InvalidInputError, match="not in the index"):
        core.memory.add(project, new(anchors=[AnchorSpec(project / "new.py")]))
    with pytest.raises(InvalidInputError, match="outside project"):
        core.memory.add(project, new(anchors=[AnchorSpec(tmp_path)]))
    with pytest.raises(InvalidInputError, match="not parsed"):
        core.memory.add(project, new(anchors=[AnchorSpec(project / "README.md", "Intro")]))
    assert core.memory.list_memories(project) == []  # nothing half-written


def test_ids_resolve_by_unique_prefix(core: Core, project: Path) -> None:
    memory = core.memory.add(project, new())
    assert core.memory.get(project, memory.id[:6].upper()).memory.id == memory.id
    with pytest.raises(InvalidInputError, match="at least 4"):
        core.memory.get(project, memory.id[:3])
    with pytest.raises(MemoryNotFoundError):
        core.memory.get(project, "ffffffff" if not memory.id.startswith("f") else "00000000")


def test_memories_are_scoped_to_their_project(core: Core, project: Path, tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    core.projects.init_project(other)
    memory = core.memory.add(project, new())
    assert core.memory.list_memories(other) == []
    with pytest.raises(MemoryNotFoundError):
        core.memory.get(other, memory.id)


# -- freshness -------------------------------------------------------------------


def test_symbol_anchor_tracks_only_its_symbol(core: Core, project: Path) -> None:
    service = project / "billing" / "service.py"
    memory = core.memory.add(project, new(anchors=[AnchorSpec(service, "PaymentService.charge")]))
    assert issues(core, project, memory.id) == []

    # Editing a different method, and shifting line numbers, must not flag it.
    service.write_text("# header\n\n" + SERVICE.replace("-amount", "-abs(amount)"))
    reindex(core, project)
    assert issues(core, project, memory.id) == []

    service.write_text(SERVICE.replace("amount * 100", "round(amount * 100)"))
    reindex(core, project)
    assert issues(core, project, memory.id) == [FreshnessIssue.ANCHOR_CHANGED]


def test_file_anchor_tracks_the_whole_file(core: Core, project: Path) -> None:
    readme = project / "README.md"
    memory = core.memory.add(project, new(anchors=[AnchorSpec(readme)]))
    readme.write_text("# shop v2\n")
    reindex(core, project)
    assert issues(core, project, memory.id) == [FreshnessIssue.ANCHOR_CHANGED]


def test_renamed_symbol_and_deleted_file_are_missing(core: Core, project: Path) -> None:
    service = project / "billing" / "service.py"
    on_symbol = core.memory.add(
        project, new(anchors=[AnchorSpec(service, "PaymentService.refund")])
    )
    on_file = core.memory.add(
        project, new("Readme rule", anchors=[AnchorSpec(project / "README.md")])
    )

    service.write_text(SERVICE.replace("def refund", "def reverse"))
    (project / "README.md").unlink()
    reindex(core, project)

    assert issues(core, project, on_symbol.id) == [FreshnessIssue.ANCHOR_MISSING]
    assert issues(core, project, on_file.id) == [FreshnessIssue.ANCHOR_MISSING]
    # The memories themselves survive their anchors.
    assert core.memory.get(project, on_file.id).memory.anchors[0].path == "README.md"


def test_unparsed_change_falls_back_to_file_comparison(core: Core, project: Path) -> None:
    """If the file changed after parsing, symbol facts are stale; compare file hashes."""
    service = project / "billing" / "service.py"
    memory = core.memory.add(project, new(anchors=[AnchorSpec(service, "PaymentService.charge")]))
    core._conn.execute(
        "UPDATE files SET content_hash = 'changed' WHERE path = ?", ("billing/service.py",)
    )
    findings = core.memory.get(project, memory.id).memory.freshness
    assert findings is not None
    assert [f.issue for f in findings.findings] == [FreshnessIssue.ANCHOR_CHANGED]
    assert "could not be re-checked" in findings.findings[0].detail


def test_memories_age_without_verification(bitroot_home: Path, project: Path) -> None:
    clock = [datetime(2026, 1, 1, tzinfo=UTC)]
    with Core.open(Settings(home=bitroot_home)) as core:
        core.memory._clock = lambda: clock[0]
        memory = core.memory.add(project, new())
        clock[0] += timedelta(days=181)
        assert issues(core, project, memory.id) == [FreshnessIssue.AGED]
        core.memory.verify(project, memory.id, "ada")
        assert issues(core, project, memory.id) == []


def test_list_filters_and_review_queue(core: Core, project: Path) -> None:
    service = project / "billing" / "service.py"
    a = core.memory.add(
        project,
        new(
            "A",
            kind=MemoryKind.BUG,
            tags=["urgent"],
            anchors=[AnchorSpec(service, "PaymentService.charge")],
        ),
    )
    b = core.memory.add(project, new("B", kind=MemoryKind.DECISION, tags=["urgent", "money"]))
    c = core.memory.add(
        project, new("C", kind=MemoryKind.NOTE, anchors=[AnchorSpec(project / "README.md")])
    )

    def ids(**kwargs: object) -> set[str]:
        return {m.id for m in core.memory.list_memories(project, **kwargs)}  # type: ignore[arg-type]

    assert ids() == {a.id, b.id, c.id}
    assert ids(filters=MemoryFilter(kinds=[MemoryKind.BUG, MemoryKind.NOTE])) == {a.id, c.id}
    assert ids(filters=MemoryFilter(tags=["urgent", "money"])) == {b.id}
    assert ids(anchored_to=project / "billing") == {a.id}
    assert ids(anchored_to=project / "bill") == set()  # prefix of a dir name is not a match
    assert ids(anchored_to=project) == {a.id, b.id, c.id}

    service.write_text(SERVICE.replace("* 100", "* 1000"))
    reindex(core, project)
    assert ids(needs_review_only=True) == {a.id}
    assert core.index.get_status(project).memories == {"active": 3, "needs_review": 1}


# -- lifecycle -------------------------------------------------------------------


def test_verify_rebaselines_anchors(core: Core, project: Path) -> None:
    service = project / "billing" / "service.py"
    memory = core.memory.add(
        project, new(provenance=AGENT, anchors=[AnchorSpec(service, "PaymentService.charge")])
    )
    service.write_text(SERVICE.replace("* 100", "* 1000"))
    reindex(core, project)
    assert issues(core, project, memory.id) == [FreshnessIssue.ANCHOR_CHANGED]

    agent_check = core.memory.verify(project, memory.id, "claude-code", by=SourceType.AGENT)
    assert agent_check.confidence is Confidence.ASSERTED  # agents can't promote to verified
    assert agent_check.freshness is not None and not agent_check.freshness.needs_review

    human = core.memory.verify(project, memory.id, "ada", note="checked the cents rule")
    assert human.confidence is Confidence.VERIFIED
    events = core.memory.get(project, memory.id).events
    assert [(e.action, e.actor, e.detail) for e in events][1:] == [
        (MemoryAction.VERIFIED, "claude-code", None),
        (MemoryAction.VERIFIED, "ada", "checked the cents rule"),
    ]


def test_verify_refuses_when_anchor_is_gone(core: Core, project: Path) -> None:
    service = project / "billing" / "service.py"
    memory = core.memory.add(project, new(anchors=[AnchorSpec(service, "PaymentService.refund")]))
    service.write_text(SERVICE.replace("def refund", "def reverse"))
    reindex(core, project)
    with pytest.raises(InvalidStateError, match="Supersede"):
        core.memory.verify(project, memory.id, "ada")
    events = core.memory.get(project, memory.id).events
    assert [e.action for e in events] == [MemoryAction.CREATED]  # nothing recorded


def test_supersede_replaces_atomically(core: Core, project: Path) -> None:
    old = core.memory.add(project, new("Charge in cents"))
    replacement = core.memory.add(project, new("Charge in minor units"), supersedes=old.id[:8])

    previous = core.memory.get(project, old.id)
    assert previous.memory.status is MemoryStatus.SUPERSEDED
    assert previous.memory.superseded_by == replacement.id
    assert previous.memory.freshness is None  # inactive memories aren't reviewed
    assert previous.events[-1].action is MemoryAction.SUPERSEDED
    assert [m.id for m in core.memory.list_memories(project)] == [replacement.id]


def test_supersede_failure_writes_nothing(core: Core, project: Path) -> None:
    old = core.memory.add(project, new())
    core.memory.retract(project, old.id, "ada", "wrong")
    with pytest.raises(InvalidStateError, match="retracted"):
        core.memory.add(project, new("New"), supersedes=old.id)
    all_memories = core.memory.list_memories(project, MemoryFilter(statuses=list(MemoryStatus)))
    assert [m.id for m in all_memories] == [old.id]


def test_retract_keeps_the_memory_and_requires_reason(core: Core, project: Path) -> None:
    memory = core.memory.add(project, new())
    with pytest.raises(InvalidInputError, match="reason"):
        core.memory.retract(project, memory.id, "ada", "  ")
    retracted = core.memory.retract(project, memory.id, "ada", "We bill in whole units now")
    assert retracted.status is MemoryStatus.RETRACTED
    assert core.memory.list_memories(project) == []
    detail = core.memory.get(project, memory.id)
    assert detail.events[-1].detail == "We bill in whole units now"
    with pytest.raises(InvalidStateError):
        core.memory.verify(project, memory.id, "ada")


# -- possible conflicts -------------------------------------------------------------------


def test_the_same_rule_recorded_twice_is_called_identical_not_a_contradiction(
    core: Core, repo: Path
) -> None:
    """Recording one rule twice says so plainly, and the briefing does not mark the
    pair as rules that may contradict each other."""
    from typer.testing import CliRunner

    from bitroot.domain.memory import OverlapKind, possible_contradictions
    from bitroot.interfaces.cli.app import app

    core.projects.init_project(repo)
    core.index.index_project(repo, ScanOptions(use_git=False))
    args = ["memory", "add", "constraint", "Prices live in one file", "-f",
            str(repo / "src" / "main.py"), "-p", str(repo)]  # fmt: skip
    runner = CliRunner()
    assert runner.invoke(app, args).exit_code == 0
    again = runner.invoke(app, args)
    assert "identical to" in again.output and "--reason duplicate" in again.output
    memories = core.memory.list_memories(repo)
    assert [o.kind for o in core.memory.overlaps(repo)] == [OverlapKind.IDENTICAL]
    assert possible_contradictions(memories) == []


def test_overlapping_guidance_and_similar_titles_are_flagged(core: Core, repo: Path) -> None:
    from bitroot.domain.memory import OverlapKind

    core.projects.init_project(repo)
    core.index.index_project(repo, ScanOptions(use_git=False))
    main = repo / "src" / "main.py"

    def add(kind: MemoryKind, title: str, anchors: list[AnchorSpec] | None = None) -> str:
        return core.memory.add(
            repo,
            NewMemory(kind, title, "", Provenance(SourceType.HUMAN, "me"), anchors=anchors or []),
        ).id

    a = add(MemoryKind.DECISION, "Print greetings to stdout", [AnchorSpec(main)])
    b = add(MemoryKind.CONSTRAINT, "Never write to stdout in production", [AnchorSpec(main)])
    note = add(MemoryKind.NOTE, "Greeting text came from marketing", [AnchorSpec(main)])
    c = add(MemoryKind.CONVENTION, "Database migrations are append only")
    d = add(MemoryKind.NOTE, "Database migrations stay append only")

    found = {(o.kind, o.first, o.second) for o in core.memory.overlaps(repo)}
    assert (OverlapKind.SAME_CODE, a, b) in found
    assert (OverlapKind.SIMILAR_TITLE, c, d) in found
    assert not any(note in (x, y) for _, x, y in found)  # notes are not guidance
    assert {(o.first, o.second) for o in core.memory.overlaps(repo, b)} == {(a, b)}

    # Retracting one resolves the pair; context packages warn while both are active.
    package = core.search.context(repo, "print greetings stdout")
    assert any("Compare" in w for w in package.warnings)
    core.memory.retract(repo, a, "me", "superseded by the constraint")
    assert all(a not in (o.first, o.second) for o in core.memory.overlaps(repo))


def test_memory_overlaps_cli(bitroot_home: Path, repo: Path) -> None:
    runner = CliRunner()
    runner.invoke(app, ["init", str(repo)])
    runner.invoke(app, ["index", str(repo)])
    first = runner.invoke(
        app, ["memory", "add", "convention", "Use UTC timestamps everywhere", "-p", str(repo)]
    )
    assert first.exit_code == 0, first.output
    second = runner.invoke(
        app, ["memory", "add", "decision", "Use UTC timestamps everywhere now", "-p", str(repo)]
    )
    assert "compare with" in second.output
    listed = runner.invoke(app, ["memory", "overlaps", "-p", str(repo), "--json"])
    assert listed.exit_code == 0, listed.output
    assert len(json.loads(listed.output)["overlaps"]) == 1


def test_possible_contradictions_are_same_symbol_or_near_identical_titles() -> None:
    """ADR 0045: what the briefing marks. Two rules on one file usually agree."""
    from bitroot.domain.memory import (
        Anchor,
        Confidence,
        Memory,
        MemoryKind,
        MemoryStatus,
        Provenance,
        SourceType,
        possible_contradictions,
    )

    at = datetime(2026, 1, 1, tzinfo=UTC)

    def rule(n: int, title: str, symbol: str | None) -> Memory:
        return Memory(
            id=f"m{n}", project_id="p", kind=MemoryKind.CONSTRAINT, title=title, body="",
            status=MemoryStatus.ACTIVE, confidence=Confidence.VERIFIED,
            provenance=Provenance(SourceType.HUMAN, "ada"), created_at=at + timedelta(n),
            updated_at=at, last_verified_at=None,
            anchors=[Anchor("src/price.py", symbol, "h", None)],
        )  # fmt: skip

    same_file = [rule(1, "Prices are in cents", "price"), rule(2, "Log every refund", "refund")]
    assert possible_contradictions(same_file) == []
    same_symbol = [rule(3, "Discount before tax", "discount"), rule(4, "Round down", "discount")]
    assert [(o.first, o.second) for o in possible_contradictions(same_symbol)] == [("m3", "m4")]
    alike = [rule(5, "Discounts apply before tax", None), rule(6, "Discounts apply after tax", "x")]
    assert len(possible_contradictions(alike)) == 1


def test_alike_titles_about_different_files_are_not_contradictions() -> None:
    from bitroot.domain.memory import (
        Anchor,
        Confidence,
        Memory,
        MemoryKind,
        MemoryStatus,
        Provenance,
        SourceType,
        possible_contradictions,
    )  # fmt: skip

    at = datetime(2026, 1, 1, tzinfo=UTC)

    def rule(n: int, title: str, path: str, kind: MemoryKind) -> Memory:
        return Memory(
            id=f"m{n}", project_id="p", kind=kind, title=title, body="",
            status=MemoryStatus.ACTIVE, confidence=Confidence.VERIFIED,
            provenance=Provenance(SourceType.HUMAN, "ada"), created_at=at + timedelta(n),
            updated_at=at, last_verified_at=None, anchors=[Anchor(path, None, "h", None)],
        )  # fmt: skip

    parallel = [
        rule(1, "Changes to a.py are reviewed on Thursdays", "a.py", MemoryKind.CONVENTION),
        rule(2, "Changes to b.py are reviewed on Thursdays", "b.py", MemoryKind.CONVENTION),
    ]
    assert possible_contradictions(parallel) == []
    notes = [
        rule(3, "Discounts apply before tax", "a.py", MemoryKind.NOTE),
        rule(4, "Discounts apply after tax", "a.py", MemoryKind.NOTE),
    ]
    assert possible_contradictions(notes) == []  # notes are not guidance


def test_sections_of_one_rules_file_are_not_overlaps_for_sharing_it() -> None:
    """ADR 0048: every imported section points at its rules file; that is not a
    subject they share. Sections that name the same code still overlap."""
    from bitroot.domain.memory import (
        Anchor,
        Confidence,
        Memory,
        MemoryKind,
        MemoryStatus,
        Provenance,
        SourceType,
        find_overlaps,
        possible_contradictions,
    )  # fmt: skip

    at = datetime(2026, 1, 1, tzinfo=UTC)

    def section(n: int, title: str, *paths: str) -> Memory:
        return Memory(
            id=f"m{n}", project_id="p", kind=MemoryKind.INSTRUCTION, title=title, body="",
            status=MemoryStatus.ACTIVE, confidence=Confidence.ASSERTED,
            provenance=Provenance(SourceType.SYSTEM, "import"), created_at=at + timedelta(n),
            updated_at=at, last_verified_at=None,
            anchors=[Anchor(p, None, "h", None) for p in paths],
        )  # fmt: skip

    unrelated = [
        section(1, "CLAUDE.md: Tests", "CLAUDE.md"),
        section(2, "CLAUDE.md: Prices", "CLAUDE.md", "src/shop/prices.py"),
        section(3, "AGENTS.md: Style", "AGENTS.md"),
    ]
    assert find_overlaps(unrelated) == []
    assert possible_contradictions(unrelated) == []
    same_code = [
        section(4, "CLAUDE.md: Prices", "CLAUDE.md", "src/shop/prices.py"),
        section(5, "CLAUDE.md: Refunds", "CLAUDE.md", "src/shop/prices.py"),
    ]
    assert [o.detail for o in find_overlaps(same_code)] == [
        "both give guidance on src/shop/prices.py (instruction, instruction)"
    ]


def test_numbered_or_prefixed_titles_are_not_alike() -> None:
    from datetime import UTC, datetime

    from bitroot.domain.memory import (
        Confidence,
        Memory,
        MemoryKind,
        MemoryStatus,
        Provenance,
        SourceType,
        possible_contradictions,
    )

    at = datetime(2026, 1, 1, tzinfo=UTC)

    def rule(n: int, title: str) -> Memory:
        return Memory(
            id=f"m{n}", project_id="p", kind=MemoryKind.INSTRUCTION, title=title, body="",
            status=MemoryStatus.ACTIVE, confidence=Confidence.ASSERTED,
            provenance=Provenance(SourceType.SYSTEM, "import"), created_at=at,
            updated_at=at, last_verified_at=None, anchors=[],
        )  # fmt: skip

    # QA-7: imported titles share their "CLAUDE.md:" prefix, and "42" was too short to count.
    parallel = [rule(1, "CLAUDE.md: Rule 42"), rule(2, "CLAUDE.md: Rule 102")]
    assert possible_contradictions(parallel) == []
    alike = [
        rule(3, "CLAUDE.md: Discounts apply before tax"),
        rule(4, "AGENTS.md: Discounts apply after tax"),
    ]
    assert len(possible_contradictions(alike)) == 1
