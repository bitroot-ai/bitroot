"""HTTP endpoints declared in code, found from syntax alone (ADR 0018).

Recognised forms (each a common convention, never a guess about runtime behaviour):

* **decorator** (Python: FastAPI, Flask, Starlette-style):
  ``@app.get("/x")``, ``@router.post("/x")``, ``@bp.route("/x", methods=["GET", "POST"])``,
  ``@app.api_route(...)``, ``@app.websocket("/ws")``. The path must be a plain string
  starting with ``/``.
* **django**: ``path("x/", view)`` / ``re_path(r"^x/$", view)`` in a ``urls.py`` or any
  module that assigns ``urlpatterns``.
  ``include(...)`` entries are skipped: their prefix composition is not resolved.
* **express-style** (JS/TS: Express, Fastify, Hono, Koa-router): ``app.get("/x", handler)``
  where the receiver is named like a server or router (``app``, ``server``, ``router``,
  ``api``, ``fastify``, ``*Router``) and there are at least two arguments. HTTP clients
  (``axios.get(url)``) do not match that naming.
* **next-app**: ``app/**/route.ts`` exporting ``GET``/``POST``/... functions.
* **next-pages**: ``pages/api/**`` files (method ``ANY``).
* **go-net-http** (Go): ``http.HandleFunc("/x", h)``, ``http.Handle(...)`` and the same
  on a mux (``mux.HandleFunc("GET /items/{id}", h)``; Go 1.22 method patterns give the
  method, otherwise ``ANY``).
* **go-router** (Go: Gin, Echo, Chi, Fiber, gorilla-style groups): ``r.GET("/x", h)``,
  ``e.Post("/x", h)``, ``g.Any("/x", h)`` on a receiver named like a router (``r``,
  ``router``, ``e``, ``app``, ``g``, ``api``, ``mux``, ``srv``, ``server``, ``v1``…,
  ``*Router``, ``*Group``, ``*Mux``) with at least two arguments.

Route paths are reported as written. Router prefixes added elsewhere (``include_router(
prefix=...)``, ``app.use("/api", router)``) are not applied, so a path may be relative
to a mount point.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

import tree_sitter as ts

from bitroot.domain.models import CodeSymbol, HttpRoute, SymbolKind
from bitroot.parser.common import dotted_name, text

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
_VERB_ATTRS = frozenset(m.lower() for m in HTTP_METHODS)
_PY_ROUTE_ATTRS = _VERB_ATTRS | {"route", "api_route", "websocket"}
_JS_ROUTE_ATTRS = _VERB_ATTRS | {"all"}
_JS_RECEIVER = re.compile(
    r"^(app|application|server|router|routes|api|fastify|hono|koa|r|[a-z]\w*Router|[a-z]\w*Routes)$"
)
_DJANGO_CALLS = frozenset({"path", "re_path", "url", "django.urls.path", "django.urls.re_path"})
_JS_EXTENSIONS = frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"})
_MAX_ROUTE_CHARS = 300


def _route(value: str) -> str:
    return value if len(value) <= _MAX_ROUTE_CHARS else value[: _MAX_ROUTE_CHARS - 1] + "…"


# -- Python ---------------------------------------------------------------------------


def _py_string(node: ts.Node | None) -> str | None:
    """A plain string literal's value; None for f-strings with substitutions."""
    if node is None:
        return None
    if node.type == "concatenated_string":
        parts = [_py_string(c) for c in node.named_children]
        return None if any(p is None for p in parts) else "".join(p or "" for p in parts)
    if node.type != "string":
        return None
    if any(c.type == "interpolation" for c in node.named_children):
        return None
    return "".join(text(c) for c in node.named_children if c.type == "string_content")


def _py_qualified(definition: ts.Node) -> str | None:
    """``Class.method`` for a definition, from its enclosing classes and functions."""
    names: list[str] = []
    node: ts.Node | None = definition
    while node is not None:
        if node.type in ("function_definition", "class_definition"):
            name = text(node.child_by_field_name("name"))
            if not name:
                return None
            names.append(name)
        node = node.parent
    return ".".join(reversed(names)) or None


def _py_methods(arguments: ts.Node, attr: str) -> list[str]:
    if attr == "websocket":
        return ["WS"]
    if attr in _VERB_ATTRS:
        return [attr.upper()]
    for arg in arguments.named_children:
        if arg.type == "keyword_argument" and text(arg.child_by_field_name("name")) == "methods":
            value = arg.child_by_field_name("value")
            if value is not None and value.type in ("list", "tuple", "set"):
                found = [_py_string(v) for v in value.named_children]
                methods = sorted({m.upper() for m in found if m})
                if methods:
                    return methods
    return ["GET"]  # Flask route() and FastAPI api_route() default


def python_routes(root: ts.Node, path: str) -> list[HttpRoute]:
    routes: list[HttpRoute] = []
    is_urls = PurePosixPath(path).name == "urls.py" or _defines_urlpatterns(root)
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "decorated_definition":
            definition = node.child_by_field_name("definition")
            handler = _py_qualified(definition) if definition is not None else None
            for decorator in node.named_children:
                if decorator.type != "decorator" or not decorator.named_children:
                    continue
                call = decorator.named_children[0]
                if call.type != "call":
                    continue
                function = call.child_by_field_name("function")
                arguments = call.child_by_field_name("arguments")
                if function is None or function.type != "attribute" or arguments is None:
                    continue
                attr = text(function.child_by_field_name("attribute"))
                if attr not in _PY_ROUTE_ATTRS:
                    continue
                positional = [a for a in arguments.named_children if a.type != "keyword_argument"]
                route = _py_string(positional[0]) if positional else None
                if route is None:
                    for a in arguments.named_children:
                        if a.type == "keyword_argument" and text(a.child_by_field_name("name")) in (
                            "path",
                            "rule",
                        ):
                            route = _py_string(a.child_by_field_name("value"))
                if route is None or not route.startswith("/"):
                    continue
                for method in _py_methods(arguments, attr):
                    routes.append(
                        HttpRoute(method, _route(route), handler,
                                  decorator.start_point.row + 1, "decorator")
                    )  # fmt: skip
        elif is_urls and node.type == "call":
            django = _django_route(node)
            if django is not None:
                routes.append(django)
        stack.extend(reversed(node.named_children))
    return routes


def _defines_urlpatterns(root: ts.Node) -> bool:
    """A module-level ``urlpatterns = ...`` (or ``+=``): Django's URLconf convention."""
    for statement in root.named_children:
        if statement.type != "expression_statement" or not statement.named_children:
            continue
        expression = statement.named_children[0]
        if (
            expression.type in ("assignment", "augmented_assignment")
            and text(expression.child_by_field_name("left")) == "urlpatterns"
        ):
            return True
    return False


def _django_route(call: ts.Node) -> HttpRoute | None:
    if dotted_name(call.child_by_field_name("function")) not in _DJANGO_CALLS:
        return None
    arguments = call.child_by_field_name("arguments")
    if arguments is None:
        return None
    positional = [a for a in arguments.named_children if a.type != "keyword_argument"]
    if len(positional) < 2:
        return None
    pattern = _py_string(positional[0])
    if pattern is None:
        return None
    view = positional[1]
    handler: str | None
    if view.type == "call":
        callee = dotted_name(view.child_by_field_name("function"))
        if callee is None or callee.split(".")[-1] == "include":
            return None
        handler = callee.removesuffix(".as_view")
    else:
        handler = dotted_name(view)
    route = pattern if pattern.startswith(("/", "^")) else "/" + pattern
    return HttpRoute("ANY", _route(route), handler, call.start_point.row + 1, "django")


# -- JavaScript / TypeScript ----------------------------------------------------------


def _js_string(node: ts.Node | None) -> str | None:
    if node is None:
        return None
    if node.type == "string":
        return "".join(text(c) for c in node.named_children if c.type == "string_fragment")
    if node.type == "template_string":
        if any(c.type == "template_substitution" for c in node.named_children):
            return None
        return text(node)[1:-1]
    return None


def _js_handler(node: ts.Node, enclosing: str | None) -> str | None:
    name = dotted_name(node)
    if name is not None:
        return name
    return enclosing


def js_routes(root: ts.Node) -> list[HttpRoute]:
    routes: list[HttpRoute] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "call_expression":
            route = _express_route(node)
            if route is not None:
                routes.append(route)
        stack.extend(reversed(node.named_children))
    return routes


def _express_route(call: ts.Node) -> HttpRoute | None:
    function = call.child_by_field_name("function")
    arguments = call.child_by_field_name("arguments")
    if function is None or function.type != "member_expression" or arguments is None:
        return None
    attr = text(function.child_by_field_name("property"))
    receiver = function.child_by_field_name("object")
    if attr not in _JS_ROUTE_ATTRS or receiver is None or receiver.type != "identifier":
        return None
    if not _JS_RECEIVER.match(text(receiver)):
        return None
    args = [a for a in arguments.named_children if a.type != "comment"]
    if len(args) < 2:
        return None
    route = _js_string(args[0])
    if route is None or not route.startswith("/"):
        return None
    handler = dotted_name(args[-1])
    method = "ANY" if attr == "all" else attr.upper()
    return HttpRoute(method, _route(route), handler, call.start_point.row + 1, "express-style")


# -- Go ---------------------------------------------------------------------------------

_GO_HANDLE = frozenset({"HandleFunc", "Handle"})
_GO_VERBS = {m.title(): m for m in HTTP_METHODS} | {m: m for m in HTTP_METHODS}
_GO_ANY = frozenset({"Any", "All", "ANY"})
_GO_MUX = re.compile(r"^(http|mux|router|r|srv|server|[a-z]\w*Mux|[a-z]\w*Router)$")
_GO_ROUTER = re.compile(
    r"^(r|rt|router|e|echo|app|g|grp|group|api|mux|srv|server|v\d+|admin|"
    r"[a-z]\w*Router|[a-z]\w*Group|[a-z]\w*Mux|[a-z]\w*Routes)$"
)
_GO_PATTERN = re.compile(r"^(?:([A-Z]+)\s+)?(/\S*)$")


def _go_string(node: ts.Node | None) -> str | None:
    if node is None:
        return None
    if node.type == "interpreted_string_literal":
        raw = text(node)[1:-1]
        return None if "\\" in raw else raw
    if node.type == "raw_string_literal":
        return text(node)[1:-1]
    return None


def _go_handler(node: ts.Node | None) -> str | None:
    if node is None:
        return None
    if node.type == "call_expression":  # http.HandlerFunc(h), mw(h)
        args = node.child_by_field_name("arguments")
        inner = [a for a in args.named_children if a.type != "comment"] if args else []
        return _go_handler(inner[-1]) if inner else None
    if node.type in ("identifier", "selector_expression"):
        return text(node).replace(" ", "") or None
    return None


def go_routes(root: ts.Node) -> list[HttpRoute]:
    routes: list[HttpRoute] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == "call_expression":
            route = _go_route(node)
            if route is not None:
                routes.append(route)
        stack.extend(reversed(node.named_children))
    return routes


def _go_route(call: ts.Node) -> HttpRoute | None:
    function = call.child_by_field_name("function")
    arguments = call.child_by_field_name("arguments")
    if function is None or function.type != "selector_expression" or arguments is None:
        return None
    attr = text(function.child_by_field_name("field"))
    receiver = function.child_by_field_name("operand")
    if receiver is None or receiver.type not in ("identifier", "package_identifier"):
        return None
    name = text(receiver)
    args = [a for a in arguments.named_children if a.type != "comment"]
    if len(args) < 2:
        return None
    pattern = _go_string(args[0])
    if pattern is None:
        return None
    line = call.start_point.row + 1
    handler = _go_handler(args[-1])
    if attr in _GO_HANDLE and _GO_MUX.match(name):
        match = _GO_PATTERN.match(pattern)
        if match is None:
            return None  # host patterns ("example.com/") are not routes we can place
        method = match.group(1) or "ANY"
        if method not in HTTP_METHODS and method != "ANY":
            return None
        return HttpRoute(method, _route(match.group(2)), handler, line, "go-net-http")
    if (attr in _GO_VERBS or attr in _GO_ANY) and _GO_ROUTER.match(name):
        if not pattern.startswith("/"):
            return None
        method = "ANY" if attr in _GO_ANY else _GO_VERBS[attr]
        return HttpRoute(method, _route(pattern), handler, line, "go-router")
    return None


def file_routes(path: str, symbols: list[CodeSymbol]) -> list[HttpRoute]:
    """Next.js conventions, where the file's location is the route."""
    p = PurePosixPath(path)
    if p.suffix.lower() not in _JS_EXTENSIONS:
        return []
    parts = list(p.parts)
    if p.stem == "route" and "app" in parts[:-1]:
        start = len(parts) - 1 - parts[::-1].index("app", 1)
        segments = [
            s for s in parts[start + 1 : -1] if not (s.startswith("(") and s.endswith(")"))
            and not s.startswith("@")
        ]  # fmt: skip
        route = "/" + "/".join(segments)
        return [
            HttpRoute(s.name, _route(route), s.name, s.start_line, "next-app")
            for s in symbols
            if s.parent is None and s.kind is SymbolKind.FUNCTION and s.name in HTTP_METHODS
        ]
    for i in range(len(parts) - 2):
        if parts[i] == "pages" and parts[i + 1] == "api":
            segments = [*parts[i + 1 : -1], p.stem]
            if segments[-1] == "index":
                segments.pop()
            return [HttpRoute("ANY", _route("/" + "/".join(segments)), None, 1, "next-pages")]
    return []
