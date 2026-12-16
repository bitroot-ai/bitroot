from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.changes import ChangeType, ImpactCategory, ImpactItem
from bitroot.domain.errors import GitError, InvalidInputError
from bitroot.domain.memory import MemoryKind, Provenance, SourceType
from bitroot.domain.relationships import Resolution
from bitroot.interfaces.cli.app import app
from bitroot.parser.python import parse_python
from bitroot.services.changes import compare_symbols
from bitroot.services.memory import AnchorSpec, NewMemory
from bitroot.vcs import EMPTY_TREE, GitRepository, Hunk, SpecKind

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")

FILES = {
    "app/__init__.py": "",
    "app/pricing.py": """\
def price(amount):
    return amount * 2


def discount(amount, pct):
    return amount - pct


class Cart:
    def total(self):
        return price(1)

    def empty(self):
        return []
""",
    "app/checkout.py": """\
from app.pricing import price


def checkout():
    return price(3)


def pay():
    return checkout()
""",
    "app/legacy.py": """\
def old_helper():
    return 1
""",
    "app/report.py": """\
from app.legacy import old_helper


def report():
    return old_helper()
""",
    "tests/test_pricing.py": """\
from app.pricing import price


def test_price():
    assert price(1) == 2
""",
    "tests/test_checkout.py": """\
from app.checkout import pay


def test_pay():
    pay()
""",
    "README.md": "# shop\n",
}


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True)
    return out.stdout.decode()


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.invalid")


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)


@pytest.fixture
def shop(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    write(root, FILES)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "initial")
    core.projects.init_project(root)
    core.index.index_project(root)
    return root


def edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def labels(items: list[ImpactItem]) -> list[str]:
    return [i.label for i in items]


# -- symbol comparison (pure) -------------------------------------------------------------


def symbols(source: str) -> list:  # type: ignore[type-arg]
    return parse_python("x.py", source.encode()).symbols


def test_moved_code_is_not_a_change() -> None:
    before = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"
    after = "# header\n\n" + before
    changes, module, _ = compare_symbols(
        "x.py", "x.py", symbols(before), symbols(after), [Hunk(0, 0, 1, 2)],
        before.splitlines(), after.splitlines(),
    )  # fmt: skip
    assert changes == []
    assert module == []  # a comment and a blank line


def test_class_is_modified_only_for_its_own_lines() -> None:
    before = "class C:\n    x = 1\n\n    def m(self):\n        return 1\n"
    member = before.replace("return 1", "return 2")
    changes, _, _ = compare_symbols(
        "x.py", "x.py", symbols(before), symbols(member), [Hunk(5, 1, 5, 1)]
    )
    assert [(c.qualified_name, c.change) for c in changes] == [("C.m", ChangeType.MODIFIED)]

    own = before.replace("x = 1", "x = 2")
    changes, _, _ = compare_symbols(
        "x.py", "x.py", symbols(before), symbols(own), [Hunk(2, 1, 2, 1)]
    )
    assert [c.qualified_name for c in changes] == ["C"]


def test_signature_change_added_deleted_and_module_lines() -> None:
    before = "import os\n\n\ndef a(x):\n    return x\n\n\ndef gone():\n    pass\n"
    after = "import sys\n\n\ndef a(x, y):\n    return x\n\n\ndef new():\n    pass\n"
    changes, module, _ = compare_symbols(
        "x.py", "x.py", symbols(before), symbols(after),
        [Hunk(1, 1, 1, 1), Hunk(4, 1, 4, 1), Hunk(8, 1, 8, 1)],
    )  # fmt: skip
    by_name = {c.qualified_name: c for c in changes}
    assert by_name["a"].change is ChangeType.MODIFIED and by_name["a"].signature_changed
    assert by_name["a"].old_signature == "def a(x)"
    assert by_name["new"].change is ChangeType.ADDED
    assert by_name["gone"].change is ChangeType.DELETED
    assert module == [1]


def test_repeated_names_are_matched_in_order() -> None:
    before = (
        "class C:\n    @property\n    def v(self):\n        return 1\n\n"
        "    @v.setter\n    def v(self, value):\n        pass\n"
    )
    after = before.replace("pass", "self._v = value")
    changes, _, _ = compare_symbols(
        "x.py", "x.py", symbols(before), symbols(after), [Hunk(8, 1, 8, 1)]
    )
    assert [(c.qualified_name, c.start_line) for c in changes] == [
        ("C.v", 6)
    ]  # the setter, decorator included


def test_import_lines_are_kept_apart_from_module_code() -> None:
    before = "from a import (\n    b,\n)\nimport os\n\nX = 1\n\n\ndef f():\n    return b\n"
    after = "from a import (\n    b,\n    c,\n)\n\nX = 2\n\n\ndef f():\n    return b\n"
    old, new = (parse_python("x.py", s.encode()) for s in (before, after))
    assert old.import_spans == [(1, 3), (4, 4)] and new.import_spans == [(1, 4)]

    def compare(hunks: list[Hunk]) -> tuple[list[int], list[int]]:
        _, module, imports = compare_symbols(
            "x.py", "x.py", old.symbols, new.symbols, hunks,
            before.splitlines(), after.splitlines(), old.import_spans, new.import_spans,
        )  # fmt: skip
        return module, imports

    # `c,` added inside the multi-line import; `import os` removed: imports only.
    assert compare([Hunk(3, 0, 3, 1), Hunk(4, 1, 4, 0)]) == ([], [3, 4])
    # A hunk that also changes module code reports both.
    assert compare([Hunk(3, 0, 3, 1), Hunk(4, 3, 5, 2)]) == ([5, 6], [3])


def test_typescript_and_go_import_spans() -> None:
    from bitroot.parser.go import parse_go
    from bitroot.parser.typescript import parse_typescript

    ts = "import {\n  a,\n  b,\n} from './x';\nexport { c } from './y';\nexport const d = a;\n"
    assert parse_typescript("m.ts", ts.encode()).import_spans == [(1, 4)]  # not the re-export
    go = 'package m\n\nimport (\n\t"fmt"\n\t"os"\n)\n\nfunc F() { fmt.Println(os.Args) }\n'
    assert parse_go("m.go", go.encode()).import_spans == [(3, 6)]


# -- git adapter --------------------------------------------------------------------------


def test_specs_and_untracked_files(shop: Path) -> None:
    repo = GitRepository(shop)
    worktree = repo.resolve_spec()
    assert worktree.kind is SpecKind.WORKTREE and worktree.new is None
    (shop / "notes.txt").write_text("a\nb\n")
    diffs = repo.diff(worktree)
    assert [(d.path, d.status.value, d.untracked) for d in diffs] == [("notes.txt", "added", True)]
    assert diffs[0].hunks == [Hunk(0, 0, 1, 2)]

    root_commit = repo.resolve_spec("HEAD")
    assert root_commit.old == EMPTY_TREE and root_commit.kind is SpecKind.COMMIT
    assert repo.subject(root_commit.new or "") == "initial"
    assert repo.read(root_commit, "app/legacy.py", "old") is None
    assert repo.read(root_commit, "app/legacy.py", "new") == FILES["app/legacy.py"].encode()

    with pytest.raises(InvalidInputError):
        repo.resolve_spec("--output=/tmp/x")
    with pytest.raises(InvalidInputError):
        repo.resolve_spec("no-such-branch")
    with pytest.raises(InvalidInputError):
        repo.resolve_spec("HEAD", staged=True)


def test_removed_lines_that_look_like_headers(shop: Path) -> None:
    write(shop, {"data.txt": "-- a/fake\n++ b/fake\nkeep\n"})
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "data")
    write(shop, {"data.txt": "keep\n", "app/legacy.py": "def old_helper():\n    return 2\n"})
    repo = GitRepository(shop)
    diffs = repo.diff(repo.resolve_spec())
    assert {d.path: d.hunks for d in diffs} == {
        "app/legacy.py": [Hunk(2, 1, 2, 1)],
        "data.txt": [Hunk(1, 2, 0, 0)],
    }


def test_rename_and_ranges(shop: Path) -> None:
    git(shop, "mv", "app/legacy.py", "app/old.py")
    git(shop, "commit", "-q", "-m", "rename")
    repo = GitRepository(shop)
    for spec in ("HEAD", "HEAD~1..HEAD", "HEAD~1...HEAD", "HEAD~1.."):
        diffs = repo.diff(repo.resolve_spec(spec))
        assert [(d.status.value, d.old_path, d.new_path) for d in diffs] == [
            ("renamed", "app/legacy.py", "app/old.py")
        ], spec


def test_not_a_git_repository(core: Core, tmp_path: Path) -> None:
    root = tmp_path / "plain"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n")
    core.projects.init_project(root)
    with pytest.raises(GitError) as err:
        core.changes.analyse(root)
    assert err.value.code == "git_error"


# -- impact ---------------------------------------------------------------------------------


def test_body_change_impact(core: Core, shop: Path) -> None:
    edit(shop, "app/pricing.py", "return amount * 2", "return amount * 3")
    core.index.index_project(shop)
    report = core.changes.analyse(shop)

    assert report.spec == "working tree vs HEAD" and report.warnings == []
    [changed] = report.files
    assert [(s.qualified_name, s.change, s.signature_changed) for s in changed.symbols] == [
        ("price", ChangeType.MODIFIED, False)
    ]
    assert labels(report.known) == [
        "app/checkout.py::checkout",
        "app/pricing.py::Cart.total",
    ]
    assert all(i.resolution is Resolution.RESOLVED for i in report.known)
    assert "app/checkout.py::pay" in labels(report.potential)
    pay = next(i for i in report.potential if i.symbol == "pay")
    assert pay.distance == 2 and pay.category is ImpactCategory.POTENTIAL
    assert "its body changed" in pay.reason
    assert labels(report.tests) == [
        "tests/test_pricing.py::test_price",
        "tests/test_checkout.py::test_pay",  # 3 hops: tests get one extra
    ]


def test_an_import_only_change_does_not_make_importers_dependents(core: Core, shop: Path) -> None:
    write(shop, {"app/audit.py": "import app.pricing\n\n\ndef audit():\n    return app.pricing\n"})
    git(shop, "add", "-A")
    git(shop, "commit", "-q", "-m", "audit")
    edit(shop, "app/pricing.py", "def price(amount):", "import os\n\n\ndef price(amount):")
    core.index.index_project(shop)
    report = core.changes.analyse(shop)
    [changed] = report.files
    assert changed.import_lines == [1] and changed.module_lines == []
    assert report.known == [] and report.potential == []

    edit(shop, "app/pricing.py", "import os\n", "import os\n\nRATE = 2\n")
    core.index.index_project(shop)
    [changed] = core.changes.analyse(shop).files
    assert changed.import_lines == [1] and changed.module_lines == [3]
    assert "app/audit.py" in [i.path for i in core.changes.analyse(shop).known]


def test_a_test_edited_with_code_it_uses_is_a_related_test(core: Core, shop: Path) -> None:
    edit(shop, "app/pricing.py", "def price(amount):", "import os\n\n\ndef price(amount):")
    edit(shop, "tests/test_pricing.py", "== 2", "== 2  # still")
    edit(shop, "tests/test_checkout.py", "pay()", "pay()  # unrelated edit")
    core.index.index_project(shop)
    report = core.changes.analyse(shop)
    [test] = report.tests  # test_checkout.py uses only unchanged code
    assert (test.path, test.changed_in_diff) == ("tests/test_pricing.py", True)
    assert "test changed in this diff" in test.reason


def test_a_package_init_imports_are_its_api(core: Core, shop: Path) -> None:
    write(shop, {"app/__init__.py": "from app.pricing import price\n"})
    core.index.index_project(shop)
    [changed] = core.changes.analyse(shop).files
    assert changed.module_lines == [1] and changed.import_lines == []


def test_signature_change_is_reported_in_reasons(core: Core, shop: Path) -> None:
    edit(shop, "app/pricing.py", "def price(amount):", "def price(amount, currency):")
    core.index.index_project(shop)
    report = core.changes.analyse(shop, depth=1)
    assert report.changed_symbols[0].signature_changed
    assert all("its signature changed" in i.reason for i in report.known)
    assert report.potential == []  # depth 1
    assert labels(report.tests) == ["tests/test_pricing.py::test_price"]


def test_committed_staged_and_unindexed_changes(core: Core, shop: Path) -> None:
    edit(shop, "app/pricing.py", "return amount - pct", "return amount - pct * 2")
    git(shop, "add", "-A")
    staged = core.changes.analyse(shop, staged=True)
    assert [s.qualified_name for s in staged.changed_symbols] == ["discount"]
    assert staged.new == "staging area"
    assert any("differ from the indexed version" in w for w in staged.warnings)

    git(shop, "commit", "-q", "-m", "discount")
    core.index.index_project(shop)
    for spec in ("HEAD", "HEAD~1..HEAD", "main~1...main"):
        report = core.changes.analyse(shop, spec)
        assert [s.qualified_name for s in report.changed_symbols] == ["discount"], spec
        assert report.warnings == []
    assert core.changes.analyse(shop, "HEAD").subject == "discount"
    assert core.changes.analyse(shop).files == []  # clean working tree


def test_deleted_symbol_name_matches(core: Core, shop: Path) -> None:
    write(shop, {"app/legacy.py": "def other():\n    return 1\n"})
    before = core.changes.analyse(shop)  # index still has old_helper: graph links
    assert labels(before.known) == ["app/report.py::report"]
    assert "it was deleted" in before.known[0].reason

    core.index.index_project(shop)  # now old_helper is gone from the graph
    after = core.changes.analyse(shop)
    deleted = [s for s in after.changed_symbols if s.change is ChangeType.DELETED]
    assert [s.qualified_name for s in deleted] == ["old_helper"]
    assert after.known == []
    [match] = after.potential
    assert match.label == "app/report.py::report"
    assert match.resolution is Resolution.INFERRED
    assert "name match only" in match.reason


def test_deleted_file_and_naming_convention_tests(core: Core, shop: Path) -> None:
    (shop / "app" / "pricing.py").unlink()
    report = core.changes.analyse(shop)  # the index still has the file
    [file] = report.files
    assert file.status == "deleted" and file.path == "app/pricing.py"
    assert {s.change for s in file.symbols} == {ChangeType.DELETED}
    assert "app/checkout.py" in {i.path for i in report.known}
    tests = {i.path: i for i in report.tests}
    assert "tests/test_pricing.py" in tests


def test_non_code_files_and_memories(core: Core, shop: Path) -> None:
    provenance = Provenance(SourceType.HUMAN, "dev")
    anchored = core.memory.add(
        shop,
        NewMemory(
            MemoryKind.DECISION, "Prices double", "Because.", provenance,
            anchors=[AnchorSpec(shop / "app/pricing.py", "price")],
        ),
    )  # fmt: skip
    core.memory.add(
        shop,
        NewMemory(
            MemoryKind.NOTE, "Carts", "Unrelated.", provenance,
            anchors=[AnchorSpec(shop / "app/pricing.py", "Cart")],
        ),
    )  # fmt: skip
    write(shop, {"README.md": "# shop\nmore\n"})
    edit(shop, "app/pricing.py", "return amount * 2", "return amount * 4")
    report = core.changes.analyse(shop)
    readme = next(f for f in report.files if f.path == "README.md")
    assert not readme.analysed and readme.note == "no parser for markdown"
    assert [m.memory.id for m in report.memories] == [anchored.id]
    assert report.memories[0].anchors == ["app/pricing.py::price"]
    assert "modified" in report.memories[0].reason


def test_limits_and_resolved_only(core: Core, shop: Path) -> None:
    with pytest.raises(InvalidInputError):
        core.changes.analyse(shop, depth=5)
    with pytest.raises(InvalidInputError):
        core.changes.analyse(shop, limit=0)
    edit(shop, "app/pricing.py", "return amount * 2", "return amount * 3")
    core.index.index_project(shop)
    report = core.changes.analyse(shop, limit=1, include_inferred=False)
    assert len(report.known) == 1 and report.totals["known_dependents"] == 2


# -- CLI -------------------------------------------------------------------------------------


def test_cli_changes(core: Core, shop: Path) -> None:
    runner = CliRunner()
    edit(shop, "app/pricing.py", "return amount * 2", "return amount * 3")
    text = runner.invoke(app, ["changes", "-p", str(shop)])
    assert text.exit_code == 0, text.output
    assert "~ price [function]" in text.output
    assert "Known dependents (2)" in text.output
    assert "not predicted failures" in text.output

    result = runner.invoke(app, ["changes", "HEAD", "-p", str(shop), "--json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["spec"] == "HEAD" and payload["totals"]["files"] == len(FILES)

    bad = runner.invoke(app, ["changes", "nope", "-p", str(shop), "--json"])
    assert bad.exit_code == 1
    assert json.loads(bad.output)["error"]["code"] == "invalid_input"


def test_project_in_a_subdirectory_of_the_repository(core: Core, tmp_path: Path) -> None:
    repo_root = tmp_path / "mono"
    project = repo_root / "services" / "shop"
    project.mkdir(parents=True)
    git(repo_root, "init", "-q", "-b", "main")
    write(project, FILES)
    write(repo_root, {"other/app.py": "def price():\n    return 0\n"})
    git(repo_root, "add", "-A")
    git(repo_root, "commit", "-q", "-m", "initial")
    core.projects.init_project(project)
    core.index.index_project(project)

    edit(project, "app/pricing.py", "return amount * 2", "return amount * 3")
    write(repo_root, {"other/app.py": "def price():\n    return 1\n"})  # outside the project
    git(repo_root, "mv", "services/shop/app/legacy.py", "services/shop/app/old.py")
    edit(project, "app/old.py", "return 1", "return 5")
    report = core.changes.analyse(project)
    assert [(f.status, f.old_path, f.path) for f in report.files] == [
        ("renamed", "app/legacy.py", "app/old.py"),
        ("modified", None, "app/pricing.py"),
    ]
    assert [s.label for s in report.changed_symbols] == [
        "app/old.py::old_helper",
        "app/pricing.py::price",
    ]
    # The index still has app/legacy.py: its dependents are found through the old path.
    assert "app/report.py::report" in labels(report.known)
    assert "app/checkout.py::checkout" in labels(report.known)


def test_tests_changed_with_the_code_are_related_tests(core: Core, shop: Path) -> None:
    edit(shop, "app/pricing.py", "return amount * 2", "return amount * 3")
    edit(shop, "tests/test_pricing.py", "== 2", "== 3")
    edit(shop, "app/checkout.py", "return price(3)", "return price(4)")
    core.index.index_project(shop)
    report = core.changes.analyse(shop)
    tests = {i.label: i for i in report.tests}
    assert tests["tests/test_pricing.py::test_price"].changed_in_diff
    assert not tests["tests/test_checkout.py::test_pay"].changed_in_diff
    # changed non-test code is listed as changed, not as its own dependent
    assert "app/checkout.py::checkout" not in labels(report.known)


def test_a_stuck_blob_reader_raises_instead_of_hanging(
    shop: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A `git cat-file --batch` that never answers once hung the suite; reads now give up."""
    import time

    from bitroot import vcs

    monkeypatch.setattr(vcs, "BLOB_TIMEOUT_S", 0.5)
    repo = GitRepository(shop)
    # A reader that accepts requests and never answers.
    repo._batch = subprocess.Popen(["sleep", "30"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    started = time.monotonic()
    with pytest.raises(GitError, match="no answer"):
        repo._blob("HEAD:./app/legacy.py")
    assert time.monotonic() - started < 10
    assert repo._batch is None  # the stuck reader was stopped
