from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.core import Core
from bitroot.domain.errors import InvalidInputError
from bitroot.domain.models import CodeReference, ReferenceKind
from bitroot.domain.relationships import RelationKind, Relationship, Resolution
from bitroot.interfaces.cli.app import app
from bitroot.parser.python import parse_python
from bitroot.parser.typescript import parse_typescript
from bitroot.scanner import ScanOptions
from bitroot.services.resolver import _strip_jsonc, load_project_config

NO_GIT = ScanOptions(use_git=False)
CALL, INHERIT, RENDER = ReferenceKind.CALL, ReferenceKind.INHERIT, ReferenceKind.RENDER

PROJECT = {
    # -- Python: src layout, relative and absolute imports, a re-exporting package
    "src/shop/__init__.py": "",
    "src/shop/billing/__init__.py": "from .payments import PaymentService\n",
    "src/shop/billing/payments.py": """
import logging
import stripe
from shop.billing.gateway import Gateway, charge_card
from . import money


class BaseService:
    def audit(self, event): ...


class PaymentService(BaseService):
    def __init__(self, gateway: Gateway | None = None):
        self.gateway = gateway

    def charge(self, amount):
        money.to_cents(amount)
        self.audit("charge")
        logging.info("charged")
        stripe.Charge.create(amount)
        return charge_card(amount)

    def refund(self, charge_id):
        self.charge(-1)
        Gateway().reverse(charge_id)
        self.gateway.status()
""",
    "src/shop/billing/gateway.py": """
class Gateway:
    def reverse(self, charge_id): ...
    def status(self): ...


class Receipt:
    def summary(self): ...


def charge_card(amount):
    def attempt(): ...
    receipt = attempt()
    receipt.summary()
    return receipt
""",
    "src/shop/billing/money.py": "def to_cents(amount): ...\n",
    "src/shop/orders.py": """
from shop.billing import PaymentService
import shop.billing.money


def place_order(cart):
    service = PaymentService()
    service.refund(cart)
    shop.billing.money.to_cents(1)
""",
    "tests/test_payments.py": """
from shop.billing.payments import PaymentService


def test_charge():
    PaymentService().charge(5)
""",
    "tests/test_money.py": "def test_cents(): ...\n",  # linked by name only
    # -- TypeScript: tsconfig paths via extends, a workspace package, barrels, JSX
    "web/package.json": '{"name": "web"}',
    "web/tsconfig.json": """{
  // JSONC: comments and trailing commas are allowed
  "extends": "./tsconfig.base.json",
  "compilerOptions": {"strict": true,},
}""",
    "web/tsconfig.base.json": '{"compilerOptions": {"paths": {"@/*": ["./src/*"]}}}',
    "web/src/components/Button.tsx": """
export default function Button() { return <span />; }
""",
    "web/src/components/Card.tsx": """
import { formatPrice } from "@shared/utils";
import Button from "./Button";
export const Card = observer((props) => { formatPrice(1); return <Button />; });
""",
    "web/src/components/index.ts": """
export * from "./Card";
export { default as Button } from "./Button";
""",
    "web/src/pages/base.ts": """
export class Base { fetch() {} }
export interface Page {}
""",
    "web/src/pages/home.tsx": """
import React from "react";
import { Card } from "@/components";
import { Base, Page } from "./base.js";
import { missing } from "./nowhere";
import { ApiClient } from "../lib/client";
export class Home extends Base implements Page {
  constructor(private readonly api: ApiClient) { super(); }
  load() { this.fetch(); this.api.request(); }
}
export function HomePage() { return <Card />; }
""",
    "web/src/lib/client.ts": "export class ApiClient { request() {} }\n",
    "web/src/pages/home.test.tsx": """
import { HomePage } from "./home";
test("renders", () => { HomePage(); });
""",
    "packages/shared/package.json": '{"name": "@shared/utils", "main": "./dist/index.js"}',
    "packages/shared/src/index.ts": "export function formatPrice(n: number) { return n; }\n",
}


@pytest.fixture
def project(core: Core, tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    write(root, PROJECT)
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    return root


def write(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content.lstrip())


def find(
    rels: list[Relationship], kind: RelationKind, source: str, target_name: str
) -> Relationship:
    """The relationship of ``kind`` from ``source`` (path or path::symbol) to the name."""
    path, _, symbol = source.partition("::")
    matches = [
        r
        for r in rels
        if r.kind is kind
        and r.source_path == path
        and (r.source_symbol or "") == symbol
        and r.target_name == target_name
    ]
    assert len(matches) == 1, f"{kind} {source} -> {target_name}: {matches}"
    return matches[0]


def target(rel: Relationship) -> tuple[str | None, str | None, Resolution, str]:
    return rel.target_path, rel.target_symbol, rel.resolution, rel.method


# -- extraction ---------------------------------------------------------------------


def test_python_references() -> None:
    source = b"""
@app.route("/x")
def handler():
    os.path.join(a)
    Service(x).run()
class A(Base, mod.Mixin, metaclass=M):
    def f(self):
        self.g()
"""
    refs = parse_python("x.py", source).references
    assert refs == [
        CodeReference(CALL, "handler", "app.route", 2),
        CodeReference(CALL, "handler", "os.path.join", 4),
        CodeReference(CALL, "handler", "Service", 5),
        CodeReference(CALL, "handler", "Service().run", 5),  # a method of what it constructs
        CodeReference(INHERIT, "A", "Base", 6),
        CodeReference(INHERIT, "A", "mod.Mixin", 6),  # metaclass= is not a base
        CodeReference(CALL, "A.f", "self.g", 8),
    ]


def test_attribute_types_are_extracted() -> None:
    python = b"""
class Config:
    repo: Repo
class A:
    def __init__(self, s: Store, u: mod.X | None = None, v: Optional[Y] = None, n: int = 1):
        self.s = s
        self.u = u
        self.v = v
        self.w: "Z" = make()
        self.c = C(1)
        other.x = s
"""
    attrs = [
        (r.source, r.target)
        for r in parse_python("x.py", python).references
        if r.kind is ReferenceKind.ATTRIBUTE
    ]
    assert attrs == [
        ("Config.repo", "Repo"),
        ("A.s", "Store"),
        ("A.u", "mod.X"),
        ("A.v", "Y"),
        ("A.w", "Z"),
        ("A.c", "C"),
    ]  # fmt: skip  (int parameters are recorded too but never resolve to a class)
    typescript = b"""
class A {
  private repo: Repo;
  maybe: Store | null;
  svc = new Svc();
  constructor(private readonly db: Db, x: number) { this.y = new ns.Y(); }
}
"""
    attrs = [
        (r.source, r.target)
        for r in parse_typescript("x.ts", typescript).references
        if r.kind is ReferenceKind.ATTRIBUTE
    ]
    assert sorted(attrs) == [
        ("A.db", "Db"), ("A.maybe", "Store"), ("A.repo", "Repo"), ("A.svc", "Svc"),
        ("A.y", "ns.Y"),
    ]  # fmt: skip


def test_typescript_references_and_wrapped_components() -> None:
    source = b"""
export class A<T> extends B<T> implements I { f() { this.g(); new C(); } }
interface K extends L<string> {}
export const Card = observer(forwardRef((props, ref) => <Menu.Item><div /></Menu.Item>));
"""
    parsed = parse_typescript("x.tsx", source)
    assert [s.qualified_name for s in parsed.symbols] == ["A", "A.f", "K", "Card"]
    assert {(r.kind, r.source, r.target) for r in parsed.references} == {
        (INHERIT, "A", "B"),
        (INHERIT, "A", "I"),
        (CALL, "A.f", "this.g"),
        (CALL, "A.f", "C"),
        (INHERIT, "K", "L"),
        (CALL, "Card", "observer"),
        (CALL, "Card", "forwardRef"),
        (RENDER, "Card", "Menu.Item"),  # lowercase <div> is not a component
    }


# -- resolution: Python -------------------------------------------------------------


def test_python_imports(core: Core, project: Path) -> None:
    rels = core.relationships.list_relationships(project)
    payments = "src/shop/billing/payments.py"
    assert target(find(rels, RelationKind.IMPORTS, payments, "logging")) == (
        None, None, Resolution.EXTERNAL, "standard_library"
    )  # fmt: skip
    assert target(find(rels, RelationKind.IMPORTS, payments, "stripe")) == (
        None, None, Resolution.EXTERNAL, "third_party"
    )  # fmt: skip
    # `from shop.billing.gateway import Gateway, charge_card`: src/ is a source root.
    gateway = [
        r for r in rels if r.source_path == payments and r.target_name == "shop.billing.gateway"
    ]
    assert {(r.target_symbol, r.resolution) for r in gateway} == {
        ("Gateway", Resolution.RESOLVED),
        ("charge_card", Resolution.RESOLVED),
    }
    # `from . import money` is a submodule.
    assert target(find(rels, RelationKind.IMPORTS, payments, ".money")) == (
        "src/shop/billing/money.py", None, Resolution.RESOLVED, "relative_module"
    )  # fmt: skip
    # Imported through the package __init__: points at the definition.
    assert target(find(rels, RelationKind.IMPORTS, "src/shop/orders.py", "shop.billing")) == (
        payments, "PaymentService", Resolution.RESOLVED, "reexport"
    )  # fmt: skip


def test_python_calls(core: Core, project: Path) -> None:
    rels = core.relationships.list_relationships(project)
    charge = "src/shop/billing/payments.py::PaymentService.charge"
    assert target(find(rels, RelationKind.CALLS, charge, "money.to_cents")) == (
        "src/shop/billing/money.py", "to_cents", Resolution.RESOLVED, "import_binding"
    )  # fmt: skip
    assert target(find(rels, RelationKind.CALLS, charge, "self.audit")) == (
        "src/shop/billing/payments.py", "BaseService.audit", Resolution.RESOLVED,
        "inherited_method",
    )  # fmt: skip
    assert target(find(rels, RelationKind.CALLS, charge, "charge_card")) == (
        "src/shop/billing/gateway.py", "charge_card", Resolution.RESOLVED, "import_binding"
    )  # fmt: skip
    # Calls into external code are not relationships.
    assert not [r for r in rels if r.target_name in ("logging.info", "stripe.Charge.create")]

    refund = "src/shop/billing/payments.py::PaymentService.refund"
    assert find(rels, RelationKind.CALLS, refund, "self.charge").method == "self_method"
    assert find(rels, RelationKind.CALLS, refund, "Gateway").target_symbol == "Gateway"
    assert target(find(rels, RelationKind.CALLS, refund, "Gateway().reverse")) == (
        "src/shop/billing/gateway.py", "Gateway.reverse", Resolution.RESOLVED, "import_binding"
    )  # fmt: skip
    # `self.gateway = gateway` where `gateway: Gateway | None`.
    assert target(find(rels, RelationKind.CALLS, refund, "self.gateway.status")) == (
        "src/shop/billing/gateway.py", "Gateway.status", Resolution.RESOLVED, "attribute_type"
    )  # fmt: skip
    # A local variable's method, defined in the same file: inferred, never resolved.
    receipt = find(rels, RelationKind.CALLS, "src/shop/billing/gateway.py::charge_card",
                   "receipt.summary")  # fmt: skip
    assert target(receipt)[1:] == ("Receipt.summary", Resolution.INFERRED, "unique_name")
    nested = find(rels, RelationKind.CALLS, "src/shop/billing/gateway.py::charge_card", "attempt")
    assert target(nested)[1:] == ("charge_card.attempt", Resolution.RESOLVED, "local_scope")
    assert find(rels, RelationKind.INHERITS, "src/shop/billing/payments.py::PaymentService",
                "BaseService").method == "same_file"  # fmt: skip

    order = "src/shop/orders.py::place_order"
    # `import shop.billing.money` then `shop.billing.money.to_cents()`.
    assert target(find(rels, RelationKind.CALLS, order, "shop.billing.money.to_cents"))[:3] == (
        "src/shop/billing/money.py", "to_cents", Resolution.RESOLVED
    )  # fmt: skip
    # `service.refund()` on a local variable: no binding, so only a labelled inference.
    assert target(find(rels, RelationKind.CALLS, order, "service.refund")) == (
        "src/shop/billing/payments.py", "PaymentService.refund", Resolution.INFERRED,
        "unique_name",
    )  # fmt: skip


def test_test_files_link_by_import_or_naming(core: Core, project: Path) -> None:
    rels = core.relationships.list_relationships(project)
    named = [r for r in rels if r.kind is RelationKind.TESTS]
    assert [(r.source_path, r.target_path, r.resolution) for r in named] == [
        ("tests/test_money.py", "src/shop/billing/money.py", Resolution.INFERRED)
    ]  # test_payments.py imports payments.py, so naming adds nothing for it


# -- resolution: TypeScript ---------------------------------------------------------


def test_typescript_imports(core: Core, project: Path) -> None:
    rels = core.relationships.list_relationships(project)
    home = "web/src/pages/home.tsx"
    assert target(find(rels, RelationKind.IMPORTS, home, "react"))[2:] == (
        Resolution.EXTERNAL, "third_party"
    )  # fmt: skip
    # tsconfig "paths" (from the extended base config) + barrel `export *` → definition.
    assert target(find(rels, RelationKind.IMPORTS, home, "@/components")) == (
        "web/src/components/Card.tsx", "Card", Resolution.RESOLVED, "reexport"
    )  # fmt: skip
    # `./base.js` names the TypeScript source.
    base = [r for r in rels if r.source_path == home and r.target_name == "./base.js"]
    assert {(r.target_path, r.target_symbol) for r in base} == {
        ("web/src/pages/base.ts", "Base"),
        ("web/src/pages/base.ts", "Page"),
    }
    assert target(find(rels, RelationKind.IMPORTS, home, "./nowhere"))[2:] == (
        Resolution.UNRESOLVED, "relative_path"
    )  # fmt: skip
    # Workspace package whose entry points at an unbuilt dist/: src/ by convention.
    card = "web/src/components/Card.tsx"
    assert target(find(rels, RelationKind.IMPORTS, card, "@shared/utils")) == (
        "packages/shared/src/index.ts", "formatPrice", Resolution.INFERRED,
        "workspace_package_convention",
    )  # fmt: skip


def test_typescript_calls_renders_and_heritage(core: Core, project: Path) -> None:
    rels = core.relationships.list_relationships(project)
    card = "web/src/components/Card.tsx::Card"
    assert target(find(rels, RelationKind.RENDERS, card, "Button")) == (
        "web/src/components/Button.tsx", "Button", Resolution.RESOLVED, "import_binding"
    )  # fmt: skip
    assert find(rels, RelationKind.CALLS, card, "formatPrice").resolution is Resolution.INFERRED
    assert find(
        rels, RelationKind.RENDERS, "web/src/pages/home.tsx::HomePage", "Card"
    ).target_path == ("web/src/components/Card.tsx")
    home = "web/src/pages/home.tsx::Home"
    assert {r.target_symbol for r in rels if r.kind is RelationKind.INHERITS and
            f"{r.source_path}::{r.source_symbol}" == home} == {"Base", "Page"}  # fmt: skip
    assert target(find(rels, RelationKind.CALLS, f"{home}.load", "this.fetch"))[:2] == (
        "web/src/pages/base.ts", "Base.fetch"
    )  # fmt: skip
    # `constructor(private readonly api: ApiClient)` declares the attribute's type.
    assert target(find(rels, RelationKind.CALLS, f"{home}.load", "this.api.request")) == (
        "web/src/lib/client.ts", "ApiClient.request", Resolution.RESOLVED, "attribute_type"
    )  # fmt: skip


def test_jsonc_and_config_loading() -> None:
    assert json.loads(_strip_jsonc('{"a": "//x", /* c */ "b": [1, 2,], // d\n}')) == {
        "a": "//x",
        "b": [1, 2],
    }
    files = {
        "app/tsconfig.json": b'{"compilerOptions": {"baseUrl": "src"}}',
        "broken/package.json": b"{nope",
    }
    config = load_project_config(files, files.get)
    assert [(c.directory, c.base_url) for c in config.tsconfigs] == [("app", "app/src")]
    assert config.problems == ("broken/package.json: not valid JSON",)


# -- graph queries --------------------------------------------------------------------


def test_dependents_and_dependencies(core: Core, project: Path) -> None:
    payments = project / "src/shop/billing/payments.py"
    direct = core.relationships.dependents(project, payments, "PaymentService.charge")
    labels = {e.label: e for e in direct.results}
    assert set(labels) == {
        "src/shop/billing/payments.py::PaymentService.refund",
        "tests/test_payments.py::test_charge",
    }
    assert labels["tests/test_payments.py::test_charge"].is_test

    # `service.refund()` is only an inferred link: hidden when asking for certainty.
    refund = core.relationships.dependents(project, payments, "PaymentService.refund")
    order = next(e for e in refund.results if e.label == "src/shop/orders.py::place_order")
    assert order.resolution is Resolution.INFERRED
    certain = core.relationships.dependents(
        project, payments, "PaymentService.refund", include_inferred=False
    )
    assert "src/shop/orders.py::place_order" not in {e.label for e in certain.results}

    deps = core.relationships.dependencies(project, project / "src/shop/orders.py", depth=2)
    paths = {e.path: e for e in deps.results}
    assert set(paths) >= {"src/shop/billing/payments.py", "src/shop/billing/money.py"}
    assert paths["src/shop/billing/gateway.py"].distance == 2


def test_tests_for_and_paths(core: Core, project: Path) -> None:
    money = project / "src/shop/billing/money.py"
    tests = core.relationships.tests_for(project, money)
    assert [(e.path, e.distance, e.resolution) for e in tests.results] == [
        ("tests/test_money.py", 1, Resolution.INFERRED),  # naming convention
        ("tests/test_payments.py", 2, Resolution.RESOLVED),  # through PaymentService.charge
    ]
    chain = core.relationships.path_between(
        project, project / "src/shop/orders.py", money, "place_order", "to_cents"
    )
    assert [link.target for link in chain.links] == ["src/shop/billing/money.py::to_cents"]
    none = core.relationships.path_between(project, money, project / "src/shop/orders.py")
    assert none.links == []


def test_stats(core: Core, project: Path) -> None:
    stats = core.relationships.stats(project)
    assert stats.relationships["imports"]["external"] == 3  # logging, stripe, react
    # billing/__init__.py and orders.py; test files are not counted as dependents.
    assert ("src/shop/billing/payments.py", 2) in stats.most_depended_on
    assert stats.import_cycles == []
    assert ("react", 1) in stats.external_packages


def test_query_validation(core: Core, project: Path) -> None:
    payments = project / "src/shop/billing/payments.py"
    with pytest.raises(InvalidInputError, match="No symbol 'Nope'"):
        core.relationships.dependents(project, payments, "Nope")
    with pytest.raises(InvalidInputError, match="depth"):
        core.relationships.dependents(project, payments, depth=9)
    with pytest.raises(InvalidInputError, match="not in the index"):
        core.relationships.dependents(project, project / "missing.py")


# -- keeping relationships current -------------------------------------------------


def test_index_runs_re_derive_relationships(core: Core, project: Path) -> None:
    # A new file resolves a previously unresolved import elsewhere.
    write(project, {"web/src/pages/nowhere.ts": "export const missing = () => 1;\n"})
    core.index.index_project(project, NO_GIT)
    rels = core.relationships.list_relationships(project)
    assert find(rels, RelationKind.IMPORTS, "web/src/pages/home.tsx", "./nowhere").target_path == (
        "web/src/pages/nowhere.ts"
    )
    # Deleting a file removes its relationships and links into it.
    (project / "src/shop/billing/gateway.py").unlink()
    core.index.index_project(project, NO_GIT)
    rels = core.relationships.list_relationships(project)
    assert not [r for r in rels if "gateway.py" in (r.source_path, r.target_path or "")]
    assert core.index.get_status(project).relationships["calls"] > 0


def test_outdated_relationships_are_rebuilt_on_use(core: Core, project: Path) -> None:
    core._conn.execute("DELETE FROM relationships")
    core._conn.execute("UPDATE projects SET relationship_version = NULL")
    deps = core.relationships.dependencies(project, project / "src/shop/orders.py")
    assert deps.total > 0


# -- context and CLI ----------------------------------------------------------------


def test_context_includes_tests_and_users(core: Core, project: Path) -> None:
    package = core.search.context(project, "charge payment")
    code = {f"{h.path}::{h.title}" for h in package.code}
    assert "tests/test_payments.py::test_charge" in code  # found by search: not repeated
    assert [(r.label, r.reason) for r in package.related] == [
        ("src/shop/orders.py::place_order",
         "uses PaymentService.refund: calls (inferred, unique_name)"),
    ]  # fmt: skip

    audit = core.search.context(project, "audit event", max_code=1)
    assert audit.code[0].title == "BaseService.audit"
    assert [(r.label, r.reason) for r in audit.related] == [
        ("tests/test_payments.py::test_charge",
         "tests BaseService.audit (2 hops): calls (resolved, import_binding)"),
        ("src/shop/billing/payments.py::PaymentService.charge",
         "uses BaseService.audit: calls (resolved, inherited_method)"),
    ]  # fmt: skip
    assert core.search.context(project, "audit event", max_related=0).related == []


runner = CliRunner()


def test_cli_graph_commands(bitroot_home: Path, tmp_path: Path) -> None:
    root = tmp_path / "proj"
    write(root, PROJECT)
    runner.invoke(app, ["init", str(root)])
    runner.invoke(app, ["index", str(root)])
    payments = f"{root}/src/shop/billing/payments.py"

    result = runner.invoke(app, ["graph", "dependents", f"{payments}::PaymentService.charge"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[0] == (
        "Dependents of src/shop/billing/payments.py::PaymentService.charge (depth 1): 2 found"
    )
    assert "tests/test_payments.py::test_charge [test]" in result.output

    deps = json.loads(
        runner.invoke(app, ["graph", "deps", f"{root}/src/shop/orders.py", "--json"]).output
    )
    assert deps["direction"] == "dependencies" and deps["total"] >= 2

    tests = runner.invoke(app, ["graph", "tests", f"{root}/src/shop/billing/money.py"])
    assert "tests (inferred, naming_convention)" in tests.output

    path = runner.invoke(
        app, ["graph", "path", f"{root}/src/shop/orders.py::place_order", payments]
    )
    assert "-> src/shop/billing/payments.py::PaymentService" in path.output

    stats = runner.invoke(app, ["graph", "stats", "-p", str(root)])
    assert "External packages" in stats.output

    bad = runner.invoke(app, ["graph", "deps", f"{payments}::", "--json"])
    assert json.loads(bad.output)["error"]["code"] == "invalid_input"
    status = runner.invoke(app, ["status", str(root)])
    assert "Links:" in status.output


def test_self_referencing_attribute_type_does_not_recurse(core: Core, tmp_path: Path) -> None:
    # Django has `self.data = self.data.copy()`: the attribute's "type" names itself.
    root = tmp_path / "selfref"
    write(
        root,
        {
            "m.py": "class Form:\n"
            "    def __init__(self, data):\n"
            "        self.data = self.data.copy()\n"
            "        self.data.copy().update()\n",
        },
    )
    core.projects.init_project(root)
    core.index.index_project(root, NO_GIT)
    assert core.index.get_status(root).file_count == 1
