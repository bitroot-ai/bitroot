"""HTTP route detection (ADR 0018): recognised conventions, and what must not match."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.history import Interface
from bitroot.interfaces.cli.app import app
from bitroot.parser.python import parse_python
from bitroot.parser.typescript import parse_javascript, parse_typescript
from bitroot.scanner import ScanOptions


def triples(parsed) -> list[tuple[str, str, str | None]]:  # type: ignore[no-untyped-def]
    return [(r.method, r.route, r.handler) for r in parsed.routes]


def test_python_decorators() -> None:
    source = b"""
from fastapi import APIRouter
router = APIRouter()

@router.get("/users/{user_id}")
async def get_user(user_id: int): ...

@router.post("/users", status_code=201)
def create_user(): ...

@app.route("/login", methods=["GET", "POST"])
def login(): ...

@bp.route("/plain")
def plain(): ...

@app.websocket("/ws")
async def socket(ws): ...

class Views:
    @router.delete("/items/{id}")
    def remove(self, id): ...

@pytest.mark.parametrize("x", [1])
def test_x(x): ...

@cache.get("key")
def not_a_route(): ...

@app.get(f"/dyn/{name}")
def dynamic(): ...
"""
    assert triples(parse_python("api.py", source)) == [
        ("GET", "/users/{user_id}", "get_user"),
        ("POST", "/users", "create_user"),
        ("GET", "/login", "login"),
        ("POST", "/login", "login"),
        ("GET", "/plain", "plain"),
        ("WS", "/ws", "socket"),
        ("DELETE", "/items/{id}", "Views.remove"),
    ]


def test_django_urlconfs() -> None:
    source = b"""
from django.urls import include, path, re_path
from . import views
urlpatterns = [
    path("articles/<int:year>/", views.year_archive, name="year"),
    re_path(r"^about/$", views.AboutView.as_view()),
    path("api/", include("api.urls")),
]
"""
    assert triples(parse_python("blog/urls.py", source)) == [
        ("ANY", "/articles/<int:year>/", "views.year_archive"),
        ("ANY", "^about/$", "views.AboutView"),
    ]
    assert len(parse_python("blog/urls/articles.py", source).routes) == 2  # urlpatterns
    without = source.replace(b"urlpatterns = [", b"patterns = [")
    assert parse_python("blog/other.py", without).routes == []


def test_express_style() -> None:
    source = b"""
const app = express();
const userRouter = express.Router();
app.get('/health', (req, res) => res.send('ok'));
userRouter.post(`/users/:id`, auth, controller.update);
app.all('/any', handle);
axios.post('/api/x', body);
cache.get('/key', fallback);
app.get('/only-one-arg');
app.get(`/dyn/${x}`, h);
"""
    assert triples(parse_javascript("server.js", source)) == [
        ("GET", "/health", None),
        ("POST", "/users/:id", "controller.update"),
        ("ANY", "/any", "handle"),
    ]


def test_next_app_and_pages_routes() -> None:
    route = (
        b"export async function GET(req: Request) {}\n"
        b"export function POST() {}\nfunction helper() {}\n"
    )
    parsed = parse_typescript("src/app/(shop)/api/orders/[id]/route.ts", route)
    assert triples(parsed) == [
        ("GET", "/api/orders/[id]", "GET"),
        ("POST", "/api/orders/[id]", "POST"),
    ]
    assert parse_typescript("src/app/page.tsx", route).routes == []
    pages = parse_typescript("pages/api/users/index.ts", b"export default function h() {}\n")
    assert triples(pages) == [("ANY", "/api/users", None)]


@pytest.fixture
def web_repo(tmp_path: Path) -> Path:
    root = tmp_path / "web"
    (root / "api").mkdir(parents=True)
    (root / "api" / "billing.py").write_text(
        '@router.post("/subscriptions")\ndef create_subscription():\n    pass\n'
    )
    (root / "server.ts").write_text("app.get('/health', health);\n")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


def test_routes_are_indexed_and_queryable(tmp_path: Path, web_repo: Path) -> None:
    core = Core.open(Settings(home=tmp_path / "home"))
    try:
        core.projects.init_project(web_repo)
        core.index.index_project(web_repo, ScanOptions(use_git=False))
        routes = core.structure.routes(web_repo)
        assert [(r.path, r.method, r.route) for r in routes] == [
            ("api/billing.py", "POST", "/subscriptions"),
            ("server.ts", "GET", "/health"),
        ]
        assert [r.route for r in core.structure.routes(web_repo, method="post")] == [
            "/subscriptions"
        ]
        assert [r.route for r in core.structure.routes(web_repo, match="SUBSCRIPTION")] == [
            "/subscriptions"
        ]
        (web_repo / "server.ts").write_text("// no routes\n")
        core.index.index_project(web_repo, ScanOptions(use_git=False))
        assert [r.route for r in core.structure.routes(web_repo)] == ["/subscriptions"]
    finally:
        core.close()


def test_cli_routes(tmp_path: Path, web_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BITROOT_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(web_repo)
    runner = CliRunner()
    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["index"]).exit_code == 0
    text = runner.invoke(app, ["routes"])
    assert text.exit_code == 0, text.output
    assert "POST" in text.output and "/subscriptions" in text.output
    data = json.loads(runner.invoke(app, ["routes", "--json", "--method", "GET"]).output)
    assert [r["route"] for r in data] == ["/health"]


def test_context_package_lists_endpoints_the_task_names(tmp_path: Path, web_repo: Path) -> None:
    from bitroot.services.search import render_markdown

    core = Core.open(Settings(home=tmp_path / "home"))
    try:
        core.projects.init_project(web_repo)
        core.index.index_project(web_repo, ScanOptions(use_git=False))
        package = core.search.context(web_repo, "add subscription management")
        assert [r.route for r in package.routes] == ["/subscriptions"]
        assert "`POST /subscriptions`" in render_markdown(package)
        briefed = core.brief(web_repo, "add subscription management", Interface.CLI)
        assert briefed.query_id is not None
        recorded = core.history.get(web_repo, briefed.query_id)
        assert recorded.items.routes == ["POST /subscriptions @ api/billing.py:1"]
        assert core.search.context(web_repo, "fix the login page").routes == []
        assert core.search.context(web_repo, "subscription", max_routes=0).routes == []
    finally:
        core.close()


def test_words_shared_by_most_routes_are_ignored() -> None:
    from bitroot.domain.models import ProjectRoute
    from bitroot.domain.search import query_units, route_matches

    routes = [
        ProjectRoute("a.py", "GET", f"/api/{name}", None, i, "decorator")
        for i, name in enumerate(["users", "orders", "invoices", "carts", "tags"])
    ]
    assert route_matches(query_units("api changes"), routes, 5) == []
    assert [r.route for r in route_matches(query_units("api for orders"), routes, 5)] == [
        "/api/orders"
    ]
