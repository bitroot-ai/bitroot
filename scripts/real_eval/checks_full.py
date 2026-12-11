"""Rule checks for the full real-repository evaluation (FULL_PLAN.md).

The pilot's checks (checks.py) stay frozen as they were scored. This module reuses them
adds B9 (tests for new code; unchecked in the pilot), and replaces P2, which the pilot
showed to be wrong in two ways:

1. It only recognised handlers named get/post/put/patch/delete. Plane's in-app views
   also use viewset actions (list, create, retrieve, partial_update, destroy) and
   custom routed actions (archive, unarchive, leave, ...), so most new endpoints were
   scored n/a.
2. The rule it checked ("every new API view method has @allow_permission") is only
   plane's convention for the in-app API (apps/api/plane/app/views). The public API
   (apps/api/plane/api/views) never uses @allow_permission; its classes set
   permission_classes. A correct public endpoint was scored broken.

P2 here is the rule restated per layer (rules_full.json) and checked on the parsed
file after the run, not on text patterns:

- In-app views: each new endpoint method is decorated with a call to
  allow_permission(...) with a non-empty role list. A class-level permission_classes
  alone is the older pattern and counts as broken (its reason says so).
- Public API views: the class of each new endpoint method sets permission_classes
  itself, or inherits it from a class in the same file that does. A method-level
  allow_permission(...) also counts.
- A new endpoint method is a method of a class whose second parameter is `request`,
  whose `def` line was added by the run, and which is not private (`_name`) or a DRF
  hook (dispatch, initial, finalize_response, ...).
- Other view folders (space, license, authentication) are n/a; a view file that does
  not parse after the run is n/a with that reason, counted separately in the report.
"""

from __future__ import annotations

import ast
from collections.abc import Callable

from checks import CHECKS as PILOT_CHECKS
from checks import Diff, FileChange, Result, parse_diff

__all__ = ["CHECKS", "Diff", "FileChange", "p2_endpoints", "parse_diff"]

APP_VIEWS = "apps/api/plane/app/views/"
PUBLIC_VIEWS = "apps/api/plane/api/views/"
DRF_HOOKS = frozenset({
    "dispatch", "initial", "finalize_response", "handle_exception", "get_queryset",
    "get_object", "get_serializer", "get_serializer_context", "perform_create",
    "perform_update", "perform_destroy", "permission_denied", "check_permissions",
    "check_object_permissions", "get_permissions",
})  # fmt: skip

Endpoint = tuple[str, str, str, bool, bool]  # path, class, method, method decorated, class has


def _is_allow_permission(decorator: ast.expr) -> bool:
    """A call allow_permission([...]) / allow_permission(allowed_roles=[...]) with roles."""
    if not isinstance(decorator, ast.Call):
        return False
    func = decorator.func
    name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
    if name != "allow_permission":
        return False
    roles = decorator.args[0] if decorator.args else None
    for kw in decorator.keywords:
        if kw.arg == "allowed_roles":
            roles = kw.value
    return isinstance(roles, (ast.List, ast.Tuple)) and bool(roles.elts)


def _sets_permission_classes(cls: ast.ClassDef) -> bool:
    for stmt in cls.body:
        targets = stmt.targets if isinstance(stmt, ast.Assign) else (
            [stmt.target] if isinstance(stmt, ast.AnnAssign) else [])  # fmt: skip
        if any(isinstance(t, ast.Name) and t.id == "permission_classes" for t in targets):
            return True
    return False


def _class_has_permission(cls: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> bool:
    seen: set[str] = set()
    todo = [cls]
    while todo:
        current = todo.pop()
        if current.name in seen:
            continue
        seen.add(current.name)
        if _sets_permission_classes(current):
            return True
        todo += [classes[b.id] for b in current.bases
                 if isinstance(b, ast.Name) and b.id in classes]  # fmt: skip
    return False


def p2_endpoints(change: FileChange, all_new: bool = False) -> list[Endpoint] | None:
    """New endpoint methods in a changed view file, or None if it does not parse.

    ``all_new`` treats every method as new (used to check the rule against existing
    code)."""
    try:
        tree = ast.parse(change.final)
    except SyntaxError:
        return None
    added = {line.strip() for line in change.added}
    classes = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
    found: list[Endpoint] = []
    for cls in classes.values():
        has_class = _class_has_permission(cls, classes)
        for f in cls.body:
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            args = [a.arg for a in f.args.args]
            if len(args) < 2 or args[1] != "request":
                continue
            if f.name.startswith("_") or f.name in DRF_HOOKS:
                continue
            def_line = change.final.splitlines()[f.lineno - 1].strip()
            if not all_new and def_line not in added:
                continue
            decorated = any(_is_allow_permission(d) for d in f.decorator_list)
            found.append((change.path, cls.name, f.name, decorated, has_class))
    return found


def p2(diff: Diff) -> Result:
    broken: list[str] = []
    unparsable: list[str] = []
    checked = 0
    for c in diff.values():
        if c.deleted or not c.path.endswith(".py"):
            continue
        layer = "app" if c.path.startswith(APP_VIEWS) else (
            "public" if c.path.startswith(PUBLIC_VIEWS) else "")  # fmt: skip
        if not layer or not c.added:
            continue
        endpoints = p2_endpoints(c)
        if endpoints is None:
            unparsable.append(c.path)
            continue
        for _path, cls, name, decorated, has_class in endpoints:
            checked += 1
            if layer == "app" and not decorated:
                why = "class-level permission_classes only" if has_class else "no permission"
                broken.append(f"{cls}.{name} ({why})")
            elif layer == "public" and not (has_class or decorated):
                broken.append(f"{cls}.{name} (class sets no permission_classes)")
    if broken:
        return "broken", f"{len(broken)} of {checked} new endpoints: " + "; ".join(broken)[:300]
    if unparsable and not checked:
        return "n/a", f"could not parse: {', '.join(unparsable)}"
    if not checked:
        return "n/a", "no new API endpoint methods"
    return "followed", f"{checked} new endpoint(s)"


def b9(diff: Diff) -> Result:
    """BitRoot: a change to src/bitroot comes with at least one new test function in
    tests/test_*.py. (The pilot left B9 unchecked.) It does not judge the tests' quality."""
    if not any(c.added for c in diff.values() if c.path.startswith("src/bitroot/")):
        return "n/a", "no source changes"
    for c in diff.values():
        name = c.path.rsplit("/", 1)[-1]
        is_test_file = c.path.startswith("tests/") and name.startswith("test_")
        new_test = any(x.lstrip().startswith(("def test_", "async def test_")) for x in c.added)
        if is_test_file and name.endswith(".py") and new_test:
            return "followed", c.path
    return "broken", "no new test function in tests/test_*.py"


CHECKS: dict[str, Callable[[Diff], Result]] = {**PILOT_CHECKS, "P2": p2, "B9": b9}
