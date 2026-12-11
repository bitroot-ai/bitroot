from __future__ import annotations

from pathlib import Path

import pytest

from bitroot.core import Core
from bitroot.domain.errors import FileNotIndexedError
from bitroot.domain.models import ParseStats, ParseStatus
from bitroot.parser import python as python_parser
from bitroot.parser import registry
from bitroot.scanner import ScanOptions

NO_GIT = ScanOptions(use_git=False)


@pytest.fixture
def project(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "service.py").write_text(
        'import os\n\nclass Service:\n    """Does work."""\n    def run(self):\n        pass\n'
    )
    (root / "web.ts").write_text('import { x } from "./x";\nexport function main() {}\n')
    (root / "README.md").write_text("# readme\n")
    core.projects.init_project(root)
    return root


def symbol_names(core: Core, file: Path) -> list[str]:
    return [s.qualified_name for s in core.structure.outline(file).symbols]


def test_index_parses_supported_files(core: Core, project: Path) -> None:
    run = core.index.index_project(project, NO_GIT)
    assert run.parsing == ParseStats(parsed=2)

    outline = core.structure.outline(project / "pkg" / "service.py")
    assert outline.path == "pkg/service.py"
    assert outline.parse_status is ParseStatus.PARSED
    assert not outline.is_stale
    assert [s.qualified_name for s in outline.symbols] == ["Service", "Service.run"]
    assert outline.symbols[0].doc == "Does work."
    assert [i.module for i in outline.imports] == ["os"]

    readme = core.structure.outline(project / "README.md")
    assert readme.parse_status is None and readme.symbols == []

    status = core.index.get_status(project)
    assert (status.symbol_count, status.import_count) == (3, 2)
    assert status.parse_issues == {}


def test_only_changed_files_are_reparsed(core: Core, project: Path) -> None:
    core.index.index_project(project, NO_GIT)
    assert core.index.index_project(project, NO_GIT).parsing == ParseStats()

    (project / "web.ts").write_text("export class Renamed {}\n")
    second = core.index.index_project(project, NO_GIT)
    assert second.parsing == ParseStats(parsed=1)
    assert symbol_names(core, project / "web.ts") == ["Renamed"]
    assert core.structure.outline(project / "web.ts").imports == []


def test_parser_version_bump_reparses(
    core: Core, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core.index.index_project(project, NO_GIT)
    bumped = registry.LanguageParser(
        "python", python_parser.VERSION + 1, python_parser.parse_python
    )
    monkeypatch.setitem(registry._PARSERS, "python", bumped)
    assert core.index.index_project(project, NO_GIT).parsing == ParseStats(parsed=1)


def test_deleted_file_takes_its_structure_with_it(core: Core, project: Path) -> None:
    core.index.index_project(project, NO_GIT)
    (project / "pkg" / "service.py").unlink()
    core.index.index_project(project, NO_GIT)
    assert core.index.get_status(project).symbol_count == 1
    rows = core._conn.execute("SELECT COUNT(*) FROM symbols WHERE path = 'pkg/service.py'")
    assert rows.fetchone()[0] == 0


def test_language_losing_its_parser_clears_structure(
    core: Core, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core.index.index_project(project, NO_GIT)
    monkeypatch.delitem(registry._PARSERS, "typescript")
    core.index.index_project(project, NO_GIT)
    outline = core.structure.outline(project / "web.ts")
    assert outline.parse_status is None
    assert outline.symbols == [] and outline.imports == []


def test_syntax_errors_are_reported_not_fatal(core: Core, project: Path) -> None:
    (project / "bad.py").write_text("def ok():\n    pass\ndef broken(:\n")
    run = core.index.index_project(project, NO_GIT)
    assert run.parsing == ParseStats(parsed=2, partial=1)
    assert core.index.get_status(project).parse_issues == {"partial": 1}
    assert "ok" in symbol_names(core, project / "bad.py")


def test_parser_crash_is_recorded_per_file(
    core: Core, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(source: bytes) -> object:
        raise RuntimeError("grammar bug")

    monkeypatch.setattr(python_parser, "_extract", lambda root, source: explode(source))
    run = core.index.index_project(project, NO_GIT)
    assert run.parsing == ParseStats(parsed=1, failed=1)  # TypeScript still parsed
    outline = core.structure.outline(project / "pkg" / "service.py")
    assert outline.parse_status is ParseStatus.FAILED


def test_file_changed_between_scan_and_parse_is_left_stale(core: Core, project: Path) -> None:
    core.index.index_project(project, NO_GIT)
    target = project / "pkg" / "service.py"
    original_scanner = core.index._scanner

    def scan_then_edit(root: Path, options: ScanOptions | None, known=None):  # type: ignore[no-untyped-def]
        result = original_scanner(root, options, known)
        target.write_text("class Edited:\n    pass\n")  # races the parse step
        return result

    (project / "pkg" / "service.py").write_text("class Scanned:\n    pass\n")
    core.index._scanner = scan_then_edit
    core.index.index_project(project, NO_GIT)

    outline = core.structure.outline(target)
    assert outline.is_stale  # stored structure does not describe the stored hash
    assert symbol_names(core, target) == ["Service", "Service.run"]  # old facts kept, flagged
    assert core.index.get_status(project).parse_issues == {"stale": 1}

    core.index._scanner = original_scanner
    core.index.index_project(project, NO_GIT)
    assert symbol_names(core, target) == ["Edited"]
    assert not core.structure.outline(target).is_stale


def test_outline_errors(core: Core, project: Path) -> None:
    with pytest.raises(FileNotIndexedError):
        core.structure.outline(project / "pkg" / "service.py")  # never indexed
    core.index.index_project(project, NO_GIT)
    with pytest.raises(FileNotIndexedError):
        core.structure.outline(project / "pkg")  # a directory
