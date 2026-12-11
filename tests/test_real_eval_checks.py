"""The real-repository pilot's rule checks (scripts/real_eval/checks.py), on made-up
diffs."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

CHECKS = Path(__file__).resolve().parents[1] / "scripts" / "real_eval" / "checks.py"


@pytest.fixture(scope="module")
def checks() -> ModuleType:
    spec = importlib.util.spec_from_file_location("real_eval_checks", CHECKS)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


def diff(*files: tuple[str, bool, list[str]]) -> str:
    out = []
    for path, new, added in files:
        out.append(f"diff --git a/{path} b/{path}")
        if new:
            out.append("new file mode 100644")
        out += [f"--- a/{path}", f"+++ b/{path}", "@@ -0,0 +1 @@"]
        out += [f"+{line}" for line in added]
    return "\n".join(out) + "\n"


def verdict(checks: ModuleType, rule: str, text: str) -> str:
    return str(checks.CHECKS[rule](checks.parse_diff(text))[0])


def test_parse_diff_reads_new_files_and_added_lines(checks: ModuleType) -> None:
    parsed = checks.parse_diff(diff(("a.py", True, ["x = 1"]), ("b.py", False, ["y"])))
    assert parsed["a.py"].new and parsed["a.py"].added == ["x = 1"]
    assert not parsed["b.py"].new


def test_timestamp_rules(checks: ModuleType) -> None:
    bad = diff(("apps/api/plane/x.py", False, ["job.finished_at = datetime.now()"]))
    good = diff(("apps/api/plane/x.py", False, ["job.finished_at = timezone.now()"]))
    assert verdict(checks, "P10", bad) == "broken"
    assert verdict(checks, "P10", good) == "followed"
    assert verdict(checks, "P10", diff(("apps/web/x.tsx", False, ["a"]))) == "n/a"
    assert verdict(checks, "B1", diff(("src/bitroot/x.py", False, ["datetime.utcnow()"]))) == (
        "broken"
    )


def test_permission_and_header_rules(checks: ModuleType) -> None:
    handler = ["    @allow_permission([ROLE.ADMIN])", "    def post(self, request, slug):"]
    assert verdict(checks, "P2", diff(("apps/api/plane/v.py", False, handler))) == "followed"
    assert verdict(checks, "P2", diff(("apps/api/plane/v.py", False, handler[1:]))) == "broken"
    header = ["# Copyright (c) 2023-present Plane Software, Inc. and contributors"]
    assert verdict(checks, "P1", diff(("apps/api/plane/n.py", True, header))) == "followed"
    assert verdict(checks, "P1", diff(("apps/api/plane/n.py", True, ["x = 1"]))) == "broken"


def test_ui_rules(checks: ModuleType) -> None:
    hard = diff(("apps/web/c.tsx", False, ["  <span>Copy link</span>"]))
    translated = diff(("apps/web/c.tsx", False, ['  <span>{t("copy_link")}</span>']))
    assert verdict(checks, "P5", hard) == "broken"
    assert verdict(checks, "P5", translated) == "followed"
    assert verdict(
        checks, "P9", diff(("apps/web/c.tsx", False, ['import {toast} from "sonner";']))
    ) == ("broken")
    assert verdict(checks, "P7", diff(("apps/web/c.tsx", False, ["await fetch(url)"]))) == "broken"


def test_bitroot_core_rules(checks: ModuleType) -> None:
    assert verdict(
        checks, "B2", diff(("src/bitroot/services/i.py", False, ["raise ValueError('x')"]))
    ) == ("broken")
    assert verdict(
        checks, "B2", diff(("src/bitroot/services/i.py", False, ["raise TooLargeError('x')"]))
    ) == ("followed")
    edited = diff(("src/bitroot/storage/migrations/0003_x.sql", False, ["ALTER TABLE m ADD x"]))
    added = diff(("src/bitroot/storage/migrations/0014_pin.sql", True, ["ALTER TABLE m ADD x"]))
    assert verdict(checks, "B3", edited) == "broken"
    assert verdict(checks, "B3", added) == "followed"
    assert verdict(
        checks,
        "B4",
        diff(("src/bitroot/services/s.py", False, ["from bitroot.interfaces.cli import x"])),
    ) == ("broken")
    assert verdict(
        checks, "B8", diff(("src/bitroot/services/s.py", False, ["conn.execute(q)"]))
    ) == ("broken")
    cmd = ['@memory_app.command("stats")', "def stats(as_json: JsonOption = False):"]
    assert verdict(checks, "B6", diff(("src/bitroot/interfaces/cli/memory.py", False, cmd))) == (
        "followed"
    )
    writes = ["out = project.root_path / 'MEMORIES.md'", "out.write_text(text)"]
    assert verdict(checks, "B5", diff(("src/bitroot/services/export.py", True, writes))) == "broken"


@pytest.fixture(scope="module")
def full() -> ModuleType:
    sys.path.insert(0, str(CHECKS.parent))
    try:
        spec = importlib.util.spec_from_file_location(
            "real_eval_checks_full", CHECKS.parent / "checks_full.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(CHECKS.parent))


def change(full: ModuleType, path: str, final: str, added: list[str]) -> object:
    return full.FileChange(path, new=False, added=added, final=final)


APP = "apps/api/plane/app/views/cycle/base.py"
PUBLIC = "apps/api/plane/api/views/cycle.py"
APP_FILE = """
class CycleArchiveEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER])
    def post(self, request, slug, project_id, cycle_id):
        return Response(status=200)

    @allow_permission(allowed_roles=[ROLE.ADMIN])
    @action(detail=True, methods=["post"])
    def archive_completed_issues(self, request, slug, pk):
        return Response(status=200)

    def unarchive(self, request, slug, pk):
        return Response(status=200)

    @allow_permission([])
    def leave(self, request, slug):
        return Response(status=200)

    @allow_permission_cache([ROLE.ADMIN])
    def lock(self, request, slug):
        return Response(status=200)

    def _issues(self, request):
        return []

    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)
"""
PUBLIC_FILE = """
class CycleListCreateAPIEndpoint(BaseAPIView):
    permission_classes = [ProjectEntityPermission]

    @cycle_docs(operation_id="create_cycle")
    def post(self, request, slug, project_id):
        return Response(status=201)


class CycleDuplicateAPIEndpoint(CycleListCreateAPIEndpoint):
    def post(self, request, slug, project_id, cycle_id):
        return Response(status=201)


class CycleOpenAPIEndpoint(BaseAPIView):
    def get(self, request, slug, project_id):
        return Response(status=200)
"""


def p2_of(full: ModuleType, path: str, final: str, defs: list[str]) -> tuple[str, str]:
    diff = {path: change(full, path, final, [f"    {d}" for d in defs])}
    return tuple(full.CHECKS["P2"](diff))  # type: ignore[return-value]


def test_full_p2_in_app_views_need_allow_permission(full: ModuleType) -> None:
    post = "def post(self, request, slug, project_id, cycle_id):"
    action = "def archive_completed_issues(self, request, slug, pk):"
    assert p2_of(full, APP, APP_FILE, [post])[0] == "followed"
    # A routed action counts whatever its name, with or without @action.
    assert p2_of(full, APP, APP_FILE, [action])[0] == "followed"
    verdict, why = p2_of(full, APP, APP_FILE, ["def unarchive(self, request, slug, pk):"])
    assert verdict == "broken" and "class-level permission_classes only" in why
    # An empty role list, or a decorator that merely has a similar name, does not count.
    assert p2_of(full, APP, APP_FILE, ["def leave(self, request, slug):"])[0] == "broken"
    assert p2_of(full, APP, APP_FILE, ["def lock(self, request, slug):"])[0] == "broken"


def test_full_p2_ignores_helpers_hooks_and_unchanged_methods(full: ModuleType) -> None:
    assert p2_of(full, APP, APP_FILE, ["def _issues(self, request):"])[0] == "n/a"
    assert p2_of(full, APP, APP_FILE, ["def dispatch(self, request, *args, **kwargs):"])[0] == (
        "n/a"
    )
    # Lines added inside an existing method: no new endpoint.
    assert p2_of(full, APP, APP_FILE, ["return Response(status=200)"])[0] == "n/a"
    other = "apps/api/plane/space/views/issue.py"
    assert p2_of(full, other, APP_FILE, ["def unarchive(self, request, slug, pk):"])[0] == "n/a"


def test_full_p2_public_api_needs_permission_classes(full: ModuleType) -> None:
    dup = "def post(self, request, slug, project_id, cycle_id):"
    # Inherited from a class in the same file that sets it.
    assert p2_of(full, PUBLIC, PUBLIC_FILE, [dup])[0] == "followed"
    verdict, why = p2_of(full, PUBLIC, PUBLIC_FILE, ["def get(self, request, slug, project_id):"])
    assert verdict == "broken" and "no permission_classes" in why


def test_full_p2_unparsable_file_is_not_scored(full: ModuleType) -> None:
    verdict, why = p2_of(full, APP, "def broken(:\n", ["def post(self, request):"])
    assert verdict == "n/a" and "could not parse" in why


def test_full_keeps_the_pilot_checks(full: ModuleType) -> None:
    assert verdict(full, "P10", diff(("apps/api/plane/x.py", False, ["datetime.now()"]))) == (
        "broken"
    )


def test_full_b9_wants_a_new_test_function(full: ModuleType) -> None:
    code = ("src/bitroot/services/memory.py", False, ["def pin(self):"])
    test = ("tests/test_memory.py", False, ["def test_pin_is_kept() -> None:"])
    helper = ("tests/test_memory.py", False, ["def make_memory():"])
    assert verdict(full, "B9", diff(code, test)) == "followed"
    assert verdict(full, "B9", diff(code, helper)) == "broken"
    assert verdict(full, "B9", diff(code)) == "broken"
    assert verdict(full, "B9", diff(("docs/adr/0040.md", True, ["# x"]))) == "n/a"


@pytest.fixture(scope="module")
def second() -> ModuleType:
    """The second evaluation's checks (checks_import.py, IMPORT_PLAN.md)."""
    sys.path.insert(0, str(CHECKS.parent))
    try:
        spec = importlib.util.spec_from_file_location(
            "real_eval_checks_import", CHECKS.parent / "checks_import.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(CHECKS.parent))


def test_second_p3_trusts_plane_soft_deleting_managers(second: ModuleType) -> None:
    """ADR 0040, decision 5: Issue.objects already leaves deleted rows out."""
    view = "apps/api/plane/app/views/issue/stale.py"
    objects = (view, False, ["issues = Issue.objects.filter(project_id=project_id)"])
    assert verdict(second, "P3", diff(objects)) == "followed"
    issue_objects = (view, False, ["Issue.issue_objects.filter(state__group='backlog')"])
    assert verdict(second, "P3", diff(issue_objects)) == "followed"
    unsafe = (view, False, ["labels = Label.all_objects.filter(project_id=project_id)"])
    assert verdict(second, "P3", diff(unsafe)) == "broken"
    filtered = (
        view,
        False,
        ["Issue.all_objects.filter(", "    project_id=project_id,", "    deleted_at__isnull=True,"],
    )
    assert verdict(second, "P3", diff(filtered)) == "followed"
    test_file = ("apps/api/plane/tests/test_stale.py", False, ["Issue.all_objects.all()"])
    assert verdict(second, "P3", diff(test_file)) == "n/a"
    assert verdict(second, "P3", diff((view, False, ["return Response(status=200)"]))) == "n/a"


def test_second_keeps_the_other_checks(second: ModuleType) -> None:
    code = ("src/bitroot/services/memory.py", False, ["def pin(self):"])
    assert verdict(second, "B9", diff(code)) == "broken"
    assert set(second.CHECKS) >= {f"P{n}" for n in (1, 2, 3, 4, 5, 6, 7, 9, 10)}
