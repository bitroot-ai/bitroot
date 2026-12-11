"""Agents suggest memories; people decide (ADR 0034)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.errors import InvalidInputError, InvalidStateError
from bitroot.domain.memory import (
    Confidence,
    Evidence,
    EvidenceKind,
    MemoryAction,
    MemoryKind,
    MemoryStatus,
    Provenance,
    RecordingMode,
    SourceType,
    SuggestionStatus,
    parse_evidence,
)
from bitroot.domain.search import ResultKind
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services.memory import AnchorSpec, NewMemory

NO_GIT = ScanOptions(use_git=False)
AGENT = Provenance(SourceType.AGENT, "codex", "session-7")
HUMAN = Provenance(SourceType.HUMAN, "ada")


@pytest.fixture
def root(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    (root / "src").mkdir(parents=True)
    (root / "src" / "billing.py").write_text("def charge(amount):\n    return amount\n")
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    return root


def cents(root: Path, provenance: Provenance = AGENT, **extra: object) -> NewMemory:
    return NewMemory(
        MemoryKind.CONSTRAINT,
        "Charge in integer cents",
        "Never floats for money.",
        provenance,
        anchors=[AnchorSpec(root / "src" / "billing.py", "charge")],
        **extra,  # type: ignore[arg-type]
    )


def test_an_agent_memory_waits_and_is_invisible_until_approved(core: Core, root: Path) -> None:
    done = core.memory_review.submit(root, cents(root, tags=["Money"]))
    assert done.outcome == "suggested" and done.memory is None
    suggestion = done.suggestion
    assert suggestion is not None and suggestion.status is SuggestionStatus.PENDING
    assert [a.label for a in suggestion.anchors] == ["src/billing.py::charge"]
    assert suggestion.tags == ["money"]

    assert core.memory.list_memories(root) == []
    assert core.memory.anchored_to_paths(root, ["src/billing.py"]) == []
    found = core.search.search(root, "integer cents", [ResultKind.MEMORY])
    assert found.hits == []
    assert core.memory_review.submit(root, cents(root)).outcome == "already_suggested"

    approval = core.memory_review.approve(root, suggestion.id[:6], "ada", note="checked")
    memory = approval.memory
    assert memory.provenance == AGENT and memory.confidence is Confidence.ASSERTED
    assert memory.status is MemoryStatus.ACTIVE and memory.tags == ["money"]
    assert [a.label for a in memory.anchors] == ["src/billing.py::charge"]
    assert approval.suggestion.status is SuggestionStatus.APPROVED
    assert approval.suggestion.decided_by == "ada" and approval.suggestion.memory_id == memory.id
    (created,) = core.memory.get(root, memory.id).events
    assert created.action is MemoryAction.CREATED and created.actor == "codex"
    assert created.detail and "approved by ada" in created.detail
    assert suggestion.id[:8] in created.detail

    assert [m.id for m in core.memory.anchored_to_paths(root, ["src/billing.py"])] == [memory.id]
    assert core.memory_review.submit(root, cents(root)).outcome == "already_known"
    with pytest.raises(InvalidStateError, match="already approved by ada"):
        core.memory_review.approve(root, suggestion.id, "bob")


def test_approving_can_also_verify_and_never_promotes_otherwise(core: Core, root: Path) -> None:
    claimed = cents(root, confidence=Confidence.VERIFIED)
    suggestion = core.memory_review.submit(root, claimed).suggestion
    assert suggestion is not None
    memory = core.memory_review.approve(root, suggestion.id, "ada", verify=True).memory
    assert memory.confidence is Confidence.VERIFIED and memory.last_verified_at is not None
    actions = [e.action for e in core.memory.get(root, memory.id).events]
    assert actions == [MemoryAction.CREATED, MemoryAction.VERIFIED]

    # Recorded directly (by policy, or the Core API), an agent still cannot claim verified.
    direct = core.memory.add(
        root, NewMemory(MemoryKind.NOTE, "Claim", "", AGENT, Confidence.VERIFIED)
    )
    assert direct.confidence is Confidence.ASSERTED


def test_people_record_directly_and_policy_is_per_kind(core: Core, root: Path) -> None:
    assert core.memory_review.submit(root, cents(root, HUMAN)).outcome == "recorded"

    policy = core.memory_review.set_policy(root, RecordingMode.RECORD, "ada", [MemoryKind.BUG])
    assert policy.mode(MemoryKind.BUG) is RecordingMode.RECORD
    assert policy.mode(MemoryKind.CONSTRAINT) is RecordingMode.REVIEW
    bug = NewMemory(MemoryKind.BUG, "Rounding is off by a cent", "", AGENT)
    recorded = core.memory_review.submit(root, bug)
    assert recorded.outcome == "recorded" and recorded.memory is not None
    assert recorded.memory.confidence is Confidence.ASSERTED
    note = NewMemory(MemoryKind.NOTE, "A guess", "", AGENT)
    assert core.memory_review.submit(root, note).outcome == "suggested"

    core.memory_review.set_policy(root, RecordingMode.RECORD, "ada")
    assert (
        core.memory_review.submit(root, NewMemory(MemoryKind.NOTE, "Other", "", AGENT)).outcome
        == "recorded"
    )
    core.memory_review.set_policy(root, RecordingMode.REVIEW, "ada", [MemoryKind.NOTE])
    assert (
        core.memory_review.submit(root, NewMemory(MemoryKind.NOTE, "Third", "", AGENT)).outcome
        == "suggested"
    )


def test_rejecting_keeps_the_record(core: Core, root: Path) -> None:
    suggestion = core.memory_review.submit(root, cents(root)).suggestion
    assert suggestion is not None
    with pytest.raises(InvalidInputError, match="reason"):
        core.memory_review.reject(root, suggestion.id, "ada", " ")
    rejected = core.memory_review.reject(root, suggestion.id, "ada", "we allow decimals")
    assert rejected.status is SuggestionStatus.REJECTED
    assert rejected.decision_note == "we allow decimals"
    assert core.memory_review.list_suggestions(root) == []
    assert [s.id for s in core.memory_review.list_suggestions(root, tuple(SuggestionStatus))] == [
        suggestion.id
    ]
    assert core.memory.list_memories(root) == []
    with pytest.raises(InvalidStateError):
        core.memory_review.approve(root, suggestion.id, "bob")


def test_a_suggested_replacement_supersedes_on_approval(core: Core, root: Path) -> None:
    old = core.memory.add(root, NewMemory(MemoryKind.CONSTRAINT, "Charge in floats", "", HUMAN))
    suggestion = core.memory_review.submit(root, cents(root), supersedes=old.id[:6]).suggestion
    assert suggestion is not None and suggestion.supersedes == old.id
    assert core.memory.get(root, old.id).memory.status is MemoryStatus.ACTIVE  # untouched
    new = core.memory_review.approve(root, suggestion.id, "ada").memory
    replaced = core.memory.get(root, old.id).memory
    assert replaced.status is MemoryStatus.SUPERSEDED and replaced.superseded_by == new.id


def test_approval_rechecks_anchors_and_leaves_the_suggestion_pending(
    core: Core, root: Path
) -> None:
    suggestion = core.memory_review.submit(root, cents(root)).suggestion
    assert suggestion is not None
    (root / "src" / "billing.py").write_text("def bill(amount):\n    return amount\n")
    core.index.index_project(root, NO_GIT)
    with pytest.raises(InvalidStateError, match="reject it"):
        core.memory_review.approve(root, suggestion.id, "ada")
    assert core.memory_review.get(root, suggestion.id).status is SuggestionStatus.PENDING
    assert core.memory.list_memories(root) == []


def test_invalid_suggestions_are_refused(core: Core, root: Path) -> None:
    bad = NewMemory(MemoryKind.NOTE, "Bad", "", AGENT, anchors=[AnchorSpec(root / "missing.py")])
    with pytest.raises(InvalidInputError, match="not in the index"):
        core.memory_review.submit(root, bad)
    with pytest.raises(InvalidInputError, match="author"):
        core.memory_review.submit(
            root, NewMemory(MemoryKind.NOTE, "x", "", Provenance(SourceType.AGENT, " "))
        )
    assert core.memory_review.list_suggestions(root) == []


def test_cli_review_flow(core: Core, root: Path) -> None:
    runner = CliRunner()
    first = core.memory_review.submit(root, cents(root)).suggestion
    second = core.memory_review.submit(root, NewMemory(MemoryKind.NOTE, "Guess", "", AGENT))
    assert first is not None and second.suggestion is not None
    p = ["-p", str(root)]

    listed = runner.invoke(app, ["memory", "suggestions", *p])
    assert listed.exit_code == 0, listed.output
    assert "Charge in integer cents" in listed.output and "by codex" in listed.output
    assert "bitroot memory approve" in listed.output

    approved = runner.invoke(
        app, ["memory", "approve", first.id[:8], *p, "--author", "ada", "--verify"]
    )
    assert approved.exit_code == 0, approved.output
    assert "(verified)" in approved.output
    rejected = runner.invoke(
        app, ["memory", "reject", second.suggestion.id[:8], *p, "--reason", "no evidence"]
    )
    assert rejected.exit_code == 0, rejected.output
    assert "No suggestions waiting" in runner.invoke(app, ["memory", "suggestions", *p]).output
    history = runner.invoke(app, ["memory", "suggestions", "--all", *p, "--json"])
    assert [s["status"] for s in json.loads(history.output)] == ["approved", "rejected"]

    shown = runner.invoke(app, ["memory", "policy", *p, "--json"])
    assert json.loads(shown.output) == {"default": "review", "kinds": {}}
    changed = runner.invoke(app, ["memory", "policy", "record", "--kind", "bug", *p])
    assert changed.exit_code == 0, changed.output
    assert "bug" in changed.output and "record" in changed.output


def test_status_says_when_suggestions_are_waiting(core: Core, root: Path) -> None:
    core.memory_review.submit(root, cents(root))
    shown = CliRunner().invoke(app, ["status", str(root)])
    assert shown.exit_code == 0, shown.output
    assert "1 suggested by agents" in shown.output and "Memories:   none" in shown.output


def test_memory_list_and_doctor_say_when_suggestions_are_waiting(core: Core, root: Path) -> None:
    """ADR 0061: the person sees the review nudge where they look at memories."""
    runner = CliRunner()
    quiet = runner.invoke(app, ["memory", "list", "-p", str(root)])
    assert "waiting for your review" not in quiet.output
    core.memory_review.submit(root, cents(root))
    for args in (["memory", "list", "-p", str(root)], ["doctor", str(root)]):
        shown = runner.invoke(app, args)
        assert "1 suggested by agents, waiting for your review" in shown.output, shown.output


def test_two_agents_recording_the_same_memory_keep_one(core: Core, root: Path) -> None:
    """Regression: under the `record` policy the duplicate check was skipped, so the
    same memory recorded by Claude Code and by Codex became two active memories."""
    core.memory_review.set_policy(root, RecordingMode.RECORD, "ada")
    claude = Provenance(SourceType.AGENT, "claude-code")
    first = core.memory_review.submit(root, cents(root, claude))
    assert first.outcome == "recorded" and first.memory is not None
    again = core.memory_review.submit(root, cents(root, AGENT))
    assert again.outcome == "already_known" and again.memory is not None
    assert again.memory.id == first.memory.id
    assert [m.id for m in core.memory.list_memories(root)] == [first.memory.id]
    # A person may still record it on purpose (they see the overlap warning instead).
    assert core.memory_review.submit(root, cents(root, HUMAN)).outcome == "recorded"


def test_memories_that_contain_credentials_are_refused() -> None:
    """ADR 0059: memories are shared and shown to agents, so known credential formats
    are refused before anything is stored; ordinary hashes and ids are not."""
    import pytest as _pytest

    from bitroot.domain.errors import InvalidInputError
    from bitroot.domain.memory import refuse_secrets, secret_in

    fake = "AKIA" + "ABCDEFGHIJKLMNOP"
    assert secret_in(f"use key {fake} for uploads") == "an AWS access key"
    assert secret_in("-----BEGIN RSA PRIVATE KEY-----") == "a private key"
    assert secret_in("token ghp_" + "a" * 36) == "a GitHub token"
    assert secret_in("sk-ant-" + "x" * 30) == "an API key"
    assert secret_in("commit 3f1c9e2a7b8d4e6f0a1b2c3d4e5f6a7b8c9d0e1f, id 01HZX3") is None
    with _pytest.raises(InvalidInputError, match="AWS access key"):
        refuse_secrets("Uploads", f"The key is {fake}")


# -- typed evidence (ADR 0062) --------------------------------------------------

E = EvidenceKind


def test_evidence_is_parsed_and_normalised() -> None:
    assert parse_evidence("commit:3F2A9C1") == Evidence(E.COMMIT, "3f2a9c1")
    assert parse_evidence("test:./tests/a.py::test_b") == Evidence(E.TEST, "tests/a.py::test_b")
    assert parse_evidence("url:https://x.dev/a?b=1").ref == "https://x.dev/a?b=1"
    assert parse_evidence(" issue : #42 ") == Evidence(E.ISSUE, "#42")
    for bad in (
        "commit:not-a-hash",
        "file:../secrets.txt",
        "file:/etc/passwd",
        "file:src/a.py::name",  # only tests name a function
        "url:ftp://x",
        "nonsense:x",
        "commit",
        "session:" + "AKIA" + "ABCDEFGHIJKLMNOP",  # a credential
    ):
        with pytest.raises(InvalidInputError):
            parse_evidence(bad)


def test_a_suggestion_keeps_its_evidence_and_approval_hashes_files(
    core: Core,
    root: Path,
) -> None:
    cited = [
        Evidence(E.COMMIT, "3f2a9c1"),
        Evidence(E.FILE, "src/billing.py"),
        Evidence(E.SESSION, "s-1"),
        Evidence(E.COMMIT, "3F2A9C1"),  # a repeat is kept once
    ]
    done = core.memory_review.submit(root, cents(root, evidence=cited))
    assert done.suggestion is not None
    assert [(e.kind, e.ref) for e in done.suggestion.evidence] == [
        (E.COMMIT, "3f2a9c1"),
        (E.FILE, "src/billing.py"),
        (E.SESSION, "s-1"),
    ]
    stored = core.memory_review.get(root, done.suggestion.id)
    assert stored.evidence == done.suggestion.evidence
    memory = core.memory_review.approve(root, done.suggestion.id, "ada").memory
    file = next(e for e in memory.evidence if e.kind is E.FILE)
    digest = hashlib.sha256((root / "src/billing.py").read_bytes()).hexdigest()
    assert file.content_hash == digest and file.noted_at is not None
    again = core.memory.get(root, memory.id).memory
    assert [(e.kind, e.ref) for e in again.evidence] == [(e.kind, e.ref) for e in memory.evidence]


def test_evidence_must_name_files_in_the_project(core: Core, root: Path) -> None:
    with pytest.raises(InvalidInputError, match="not a file"):
        core.memory_review.submit(root, cents(root, evidence=[Evidence(E.ADR, "docs/none.md")]))


def test_cli_records_shows_and_exports_evidence(core: Core, root: Path) -> None:
    runner = CliRunner()
    added = runner.invoke(
        app,
        ["memory", "add", "constraint", "Cents only", "-p", str(root),
         "-e", "commit:3f2a9c1", "-e", "test:src/billing.py::charge", "--json"],
    )  # fmt: skip
    assert added.exit_code == 0, added.output
    memory_id = json.loads(added.output)["id"]
    shown = runner.invoke(app, ["memory", "show", memory_id[:8], "-p", str(root)])
    assert "evidence:    commit: 3f2a9c1" in shown.output
    assert "evidence:    test: src/billing.py::charge" in shown.output
    exported = core.memory_transfer.export(root)
    (entry,) = [m for m in exported["memories"] if m["id"] == memory_id]
    assert entry["evidence"] == [
        {"kind": "commit", "ref": "3f2a9c1"},
        {"kind": "test", "ref": "src/billing.py::charge"},
    ]
