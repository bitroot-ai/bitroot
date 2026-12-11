"""Memory export and load (TECHNICAL_DEBT R4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.errors import InvalidInputError
from bitroot.domain.memory import Confidence, MemoryKind, Provenance, SourceType
from bitroot.interfaces.cli.app import app
from bitroot.scanner import ScanOptions
from bitroot.services.memory import AnchorSpec, NewMemory

NO_GIT = ScanOptions(use_git=False)
HUMAN = Provenance(SourceType.HUMAN, "ada")
AGENT = Provenance(SourceType.AGENT, "claude-code", "session-42")


def make_project(core: Core, root: Path, with_billing: bool = True) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("def run():\n    return 1\n")
    if with_billing:
        (root / "src" / "billing.py").write_text("def charge(amount):\n    return amount\n")
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    return root


def test_export_then_load_into_another_checkout(core: Core, tmp_path: Path) -> None:
    first = make_project(core, tmp_path / "a")
    second = make_project(core, tmp_path / "b", with_billing=False)
    billing = first / "src" / "billing.py"
    core.memory.add(
        first,
        NewMemory(
            MemoryKind.CONSTRAINT, "Charge in cents", "Never floats.", HUMAN,
            tags=["money"],
            anchors=[AnchorSpec(billing, "charge"), AnchorSpec(first / "src" / "app.py")],
        ),
    )  # fmt: skip
    core.memory.add(first, NewMemory(MemoryKind.NOTE, "Agent note", "", AGENT))
    old = core.memory.add(first, NewMemory(MemoryKind.NOTE, "Old", "", HUMAN))
    core.memory.retract(first, old.id, "ada", "wrong")

    document = core.memory_transfer.export(first)
    assert document["format"] == "bitroot-memories" and document["version"] == 1
    assert [m["title"] for m in document["memories"]] == ["Charge in cents", "Agent note"]
    assert len(core.memory_transfer.export(first, include_inactive=True)["memories"]) == 3

    preview = core.memory_transfer.load(second, document, dry_run=True)
    assert preview.added == ["Charge in cents", "Agent note"]
    assert core.memory.list_memories(second) == []

    report = core.memory_transfer.load(second, document)
    assert report.added == ["Charge in cents", "Agent note"]
    assert report.dropped_anchors and "src/billing.py::charge" in report.dropped_anchors[0]
    loaded = {m.title: m for m in core.memory.list_memories(second)}
    cents = loaded["Charge in cents"]
    assert cents.provenance == HUMAN and cents.confidence is Confidence.VERIFIED
    assert [a.label for a in cents.anchors] == ["src/app.py"] and cents.tags == ["money"]
    assert loaded["Agent note"].provenance == AGENT
    assert loaded["Agent note"].confidence is Confidence.ASSERTED

    again = core.memory_transfer.load(second, document)
    assert again.added == [] and again.already_present == 2


def test_loading_never_raises_trust(core: Core, tmp_path: Path) -> None:
    root = make_project(core, tmp_path / "a")
    forged = {
        "format": "bitroot-memories",
        "version": 1,
        "memories": [
            {
                "kind": "decision", "title": "Trust me", "body": "", "confidence": "verified",
                "provenance": {"source_type": "agent", "author": "some-agent"},
            },
            {"kind": "nonsense", "title": "Bad kind", "provenance": {}},
            {
                "kind": "note", "title": "Escape", "anchors": [{"path": "../x.py"}],
                "provenance": {"source_type": "human", "author": "ada"},
            },
        ],
    }  # fmt: skip
    report = core.memory_transfer.load(root, forged)
    assert report.added == ["Trust me"]
    assert [line.split(":")[0] for line in report.skipped] == ["Bad kind", "Escape"]
    (memory,) = core.memory.list_memories(root)
    assert memory.confidence is Confidence.ASSERTED


def test_load_rejects_other_files(core: Core, tmp_path: Path) -> None:
    root = make_project(core, tmp_path / "a")
    with pytest.raises(InvalidInputError, match="format marker"):
        core.memory_transfer.load(root, {"memories": []})
    with pytest.raises(InvalidInputError, match="version"):
        core.memory_transfer.load(root, {"format": "bitroot-memories", "version": 99})


def test_cli_export_and_load(core: Core, tmp_path: Path) -> None:
    first = make_project(core, tmp_path / "a")
    second = make_project(core, tmp_path / "b")
    core.memory.add(first, NewMemory(MemoryKind.DECISION, "Use cents", "", HUMAN))
    runner = CliRunner()
    out = tmp_path / "memories.json"
    result = runner.invoke(app, ["memory", "export", "-p", str(first), "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert json.loads(out.read_text())["memories"][0]["title"] == "Use cents"
    assert out.stat().st_mode & 0o077 == 0  # readable by its owner only
    refused = runner.invoke(app, ["memory", "export", "-p", str(first), "-o", str(out)])
    assert refused.exit_code != 0 and "exists" in refused.output
    printed = runner.invoke(app, ["memory", "export", "-p", str(first)])
    assert json.loads(printed.output)["project"] == "a"
    loaded = runner.invoke(app, ["memory", "load", str(out), "-p", str(second), "--json"])
    assert loaded.exit_code == 0, loaded.output
    assert json.loads(loaded.output)["added"] == ["Use cents"]
