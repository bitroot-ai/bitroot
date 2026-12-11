"""Go support (ADR 0022): parsing, package resolution and impact."""

from __future__ import annotations

from pathlib import Path

import pytest

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.models import ParseStatus, ReferenceKind, SymbolKind
from bitroot.domain.relationships import RelationKind, Resolution
from bitroot.parser.go import parse_go
from bitroot.scanner import ScanOptions
from bitroot.services.resolver import _go_package_name

NO_GIT = ScanOptions(use_git=False)

MONEY = """\
package money

// Amount is a sum in cents.
type Amount struct{ Cents int }

type Currency string

type Pricer interface {
\tPrice() Amount
}

// Sum adds amounts.
func Sum(xs []Amount) Amount {
\ttotal := Amount{}
\tfor _, x := range xs {
\t\ttotal = total.Add(x)
\t}
\treturn total
}
"""

ADD = """\
package money

// Add returns a + b.
func (a Amount) Add(b Amount) Amount { return Amount{a.Cents + b.Cents} }
"""

CART = """\
package cart

import (
\t"fmt"

\tm "example.com/shop/money"
)

type Cart struct{ items []m.Amount }

func (c *Cart) Total() m.Amount {
\tc.log()
\treturn m.Sum(c.items)
}

func (c *Cart) log() { fmt.Println(describe(c)) }

func describe(c *Cart) string { return "cart" }
"""

CART_TEST = """\
package cart

import "testing"

func TestTotal(t *testing.T) {
\tc := &Cart{}
\t_ = c.Total()
}
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    for rel, text in {
        "go.mod": "module example.com/shop\n\ngo 1.22\n",
        "money/money.go": MONEY,
        "money/add.go": ADD,
        "cart/cart.go": CART,
        "cart/cart_test.go": CART_TEST,
    }.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


@pytest.fixture
def core(tmp_path: Path, repo: Path) -> Core:
    c = Core.open(Settings(home=tmp_path / "home"))
    c.projects.init_project(repo)
    c.index.index_project(repo, NO_GIT)
    yield c  # type: ignore[misc]
    c.close()


def test_parser_finds_types_functions_methods_imports_and_calls() -> None:
    parsed = parse_go("cart/cart.go", CART.encode())
    assert parsed.status is ParseStatus.PARSED
    assert [(s.kind, s.qualified_name, s.parent) for s in parsed.symbols] == [
        (SymbolKind.CLASS, "Cart", None),
        (SymbolKind.METHOD, "Cart.Total", "Cart"),
        (SymbolKind.METHOD, "Cart.log", "Cart"),
        (SymbolKind.FUNCTION, "describe", None),
    ]
    assert [(i.module, i.alias) for i in parsed.imports] == [
        ("fmt", None),
        ("example.com/shop/money", "m"),
    ]
    calls = {(r.source, r.target) for r in parsed.references if r.kind is ReferenceKind.CALL}
    assert calls == {
        ("Cart.Total", "self.log"),
        ("Cart.Total", "m.Sum"),
        ("Cart.log", "fmt.Println"),
        ("Cart.log", "describe"),
    }
    money = parse_go("money/money.go", MONEY.encode())
    kinds = {s.name: s.kind for s in money.symbols}
    assert kinds == {
        "Amount": SymbolKind.CLASS,
        "Currency": SymbolKind.TYPE,
        "Pricer": SymbolKind.INTERFACE,
        "Sum": SymbolKind.FUNCTION,
    }
    assert next(s for s in money.symbols if s.name == "Sum").doc == "Sum adds amounts."


def test_package_names_follow_go_conventions() -> None:
    assert _go_package_name("gopkg.in/yaml.v3") == "yaml"
    assert _go_package_name("example.com/x/v2") == "x"
    assert _go_package_name("github.com/a/go-json") == "json"


def test_relationships_follow_packages_across_files(core: Core, repo: Path) -> None:
    rels = core.relationships.list_relationships(repo)

    def find(kind: RelationKind, source: str, target: str) -> object:
        return next(
            (
                r
                for r in rels
                if r.kind is kind
                and f"{r.source_path}::{r.source_symbol}" == source
                and r.target_name == target
            ),
            None,
        )

    sum_call = find(RelationKind.CALLS, "cart/cart.go::Cart.Total", "m.Sum")
    assert sum_call is not None
    assert (sum_call.target_path, sum_call.target_symbol, sum_call.resolution) == (  # type: ignore[attr-defined]
        "money/money.go",
        "Sum",
        Resolution.RESOLVED,
    )
    add = find(RelationKind.CALLS, "money/money.go::Sum", "total.Add")
    assert add is not None  # method in another file of the package, found by unique name
    assert (add.target_path, add.resolution) == ("money/add.go", Resolution.INFERRED)  # type: ignore[attr-defined]
    log = find(RelationKind.CALLS, "cart/cart.go::Cart.Total", "self.log")
    assert log is not None and log.method == "receiver"  # type: ignore[attr-defined]
    same = find(RelationKind.CALLS, "cart/cart.go::Cart.log", "describe")
    assert same is not None and same.method == "same_package"  # type: ignore[attr-defined]
    imports = {
        (r.target_name, r.target_path, r.resolution)
        for r in rels
        if r.kind is RelationKind.IMPORTS and r.source_path == "cart/cart.go"
    }
    assert imports == {
        ("fmt", None, Resolution.EXTERNAL),
        ("example.com/shop/money", "money/money.go", Resolution.RESOLVED),
    }
    test_call = find(RelationKind.CALLS, "cart/cart_test.go::TestTotal", "c.Total")
    assert test_call is not None and test_call.target_path == "cart/cart.go"  # type: ignore[attr-defined]


def test_changing_a_go_function_lists_its_callers(core: Core, repo: Path) -> None:
    import shutil
    import subprocess

    if shutil.which("git") is None:
        pytest.skip("needs git")

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("-c", "user.email=d@example.com", "-c", "user.name=D", "add", "-A")
    git("-c", "user.email=d@example.com", "-c", "user.name=D", "commit", "-q", "-m", "init")
    core.index.refresh(repo)
    (repo / "money/money.go").write_text(MONEY.replace("return total", "return total // v2"))
    report = core.changes.analyse(repo)
    changed = {s.qualified_name for f in report.files for s in f.symbols}
    assert "Sum" in changed
    assert ("cart/cart.go", "Cart.Total") in {(i.path, i.symbol) for i in report.known}
    assert ("cart/cart_test.go", "TestTotal") in {(i.path, i.symbol) for i in report.tests}


ROUTES = """\
package api

import (
\t"net/http"
)

func Register(mux *http.ServeMux, r *gin.Engine, e *echo.Echo, router chi.Router) {
\thttp.HandleFunc("/health", health)
\tmux.HandleFunc("GET /items/{id}", h.GetItem)
\tmux.Handle("POST /items", http.HandlerFunc(createItem))
\tmux.HandleFunc("example.com/", hostOnly)
\tr.GET("/users", listUsers)
\tv1 := r.Group("/v1")
\tv1.POST("/orders", orders.Create)
\trouter.Get("/books/{id}", getBook)
\te.Any("/echo", echoAll)
\thttp.Get("https://example.com/x")
\tclient.Get("/not-a-route", nil)
\tcache.Get("/key", 1)
}
"""


def test_go_http_routes_from_common_conventions() -> None:
    parsed = parse_go("api/routes.go", ROUTES.encode())
    got = [(r.method, r.route, r.handler, r.framework) for r in parsed.routes]
    assert got == [
        ("ANY", "/health", "health", "go-net-http"),
        ("GET", "/items/{id}", "h.GetItem", "go-net-http"),
        ("POST", "/items", "createItem", "go-net-http"),
        ("GET", "/users", "listUsers", "go-router"),
        ("POST", "/orders", "orders.Create", "go-router"),
        ("GET", "/books/{id}", "getBook", "go-router"),
        ("ANY", "/echo", "echoAll", "go-router"),
    ]


def test_go_routes_reach_the_project_route_list(core: Core, repo: Path) -> None:
    (repo / "cart/http.go").write_text(
        'package cart\n\nimport "net/http"\n\n'
        'func Serve() { http.HandleFunc("POST /cart/total", total) }\n\n'
        "func total(w http.ResponseWriter, r *http.Request) {}\n"
    )
    core.index.refresh(repo)
    routes = core.structure.routes(repo)
    assert [(r.method, r.route, r.path, r.handler) for r in routes] == [
        ("POST", "/cart/total", "cart/http.go", "total")
    ]
