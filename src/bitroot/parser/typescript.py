"""TypeScript / JavaScript extractor (one extractor, three grammars).

Grammar by extension: ``.tsx`` → TSX, other TypeScript → TypeScript, JavaScript
(incl. ``.jsx``) → JavaScript. Node types are shared, so extraction is identical.

Rules:
- Classes (incl. abstract), interfaces, type aliases and enums are recorded.
- ``function`` declarations are FUNCTIONs; class ``method_definition``s and class
  fields initialised with a function (``handler = () => {}``) are METHODs.
- ``const f = () => {}`` / ``const f = function () {}`` are FUNCTIONs named ``f``, also
  when wrapped in calls such as ``observer(...)``, ``forwardRef(...)``, ``memo(...)``
  (up to three levels); the wrappers are recorded as calls made by ``f``.
- Imports: ES ``import``, re-exports (``export … from``), ``require("x")`` and
  dynamic ``import("x")`` with a literal specifier.
- References: calls and ``new`` whose callee is a plain dotted name, JSX elements
  whose name is a component (capitalised or dotted: ``<Button>``, ``<Menu.Item>``),
  and class ``extends``/``implements`` and interface ``extends``. Each is attributed
  to the innermost enclosing symbol.
- Attribute types, so ``this.repo.save()`` can be followed: typed class fields,
  ``field = new Repo()``, constructor parameter properties (``private repo: Repo``)
  and ``this.repo = new Repo()`` in methods.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from pathlib import PurePosixPath

import tree_sitter as ts
import tree_sitter_javascript
import tree_sitter_typescript

from bitroot.domain.models import (
    CodeSymbol,
    ImportRef,
    ParsedFile,
    ParseStatus,
    ReferenceKind,
    SymbolKind,
)
from bitroot.parser.common import (
    ReferenceCollector,
    callee_name,
    constant_symbol,
    dotted_name,
    first_line,
    header,
    is_constant_name,
    parser_for,
    run_extractor,
    span_hash,
    text,
)
from bitroot.parser.routes import file_routes, js_routes

VERSION = 5  # 2: symbol content hashes; 3: references (calls, renders, heritage); 4: routes;
# 5: module-level constants (ADR 0089)

_DECLARATION_KINDS: dict[str, SymbolKind] = {
    "class_declaration": SymbolKind.CLASS,
    "abstract_class_declaration": SymbolKind.CLASS,
    "function_declaration": SymbolKind.FUNCTION,
    "generator_function_declaration": SymbolKind.FUNCTION,
    "interface_declaration": SymbolKind.INTERFACE,
    "type_alias_declaration": SymbolKind.TYPE,
    "enum_declaration": SymbolKind.ENUM,
}
_METHOD_TYPES = frozenset({"method_definition", "abstract_method_signature"})
_FUNCTION_VALUES = frozenset(
    {"arrow_function", "function_expression", "function", "generator_function"}
)

Frame = tuple[ts.Node, str | None, SymbolKind | None]


def parse_typescript(path: str, source: bytes) -> ParsedFile:
    suffix = PurePosixPath(path).suffix.lower()
    grammar = (
        tree_sitter_typescript.language_tsx
        if suffix == ".tsx"
        else tree_sitter_typescript.language_typescript
    )
    return run_extractor(source, parser_for(grammar), _with_routes(path))


def parse_javascript(path: str, source: bytes) -> ParsedFile:
    # .js/.jsx/.mjs/.cjs: the JavaScript grammar handles JSX.
    return run_extractor(source, parser_for(tree_sitter_javascript.language), _with_routes(path))


def _with_routes(path: str) -> Callable[[ts.Node, bytes], ParsedFile]:
    def extract(root: ts.Node, source: bytes) -> ParsedFile:
        parsed = _extract(root, source)
        routes = js_routes(root) + file_routes(path, parsed.symbols)
        return dataclasses.replace(parsed, routes=sorted(routes, key=lambda r: r.line))

    return extract


def _extract(root: ts.Node, source: bytes) -> ParsedFile:
    symbols: list[CodeSymbol] = []
    imports: list[ImportRef] = []
    import_spans: list[tuple[int, int]] = []
    references = ReferenceCollector()
    stack: list[Frame] = [(c, None, None) for c in reversed(root.named_children)]

    def push_children(node: ts.Node | None, parent: str | None, kind: SymbolKind | None) -> None:
        if node is not None:
            stack.extend((c, parent, kind) for c in reversed(node.named_children))

    def push_body(body: ts.Node | None, owner: CodeSymbol) -> None:
        # Push the body node itself: an arrow function's body may be a bare expression
        # (e.g. `() => import("./x")`) that must be visited, not just its children.
        if body is not None:
            stack.append((body, owner.qualified_name, owner.kind))

    while stack:
        node, parent, parent_kind = stack.pop()
        kind = node.type

        if kind == "import_statement":
            imports.extend(_es_imports(node))
            import_spans.append((node.start_point.row + 1, node.end_point.row + 1))
            continue
        if kind == "export_statement" and node.child_by_field_name("source") is not None:
            imports.extend(_reexports(node))
            continue
        if kind == "call_expression":
            ref = _call_import(node)
            if ref is not None:
                imports.append(ref)
            else:
                callee = callee_name(node.child_by_field_name("function"))
                references.add(ReferenceKind.CALL, parent, callee, node)
        elif kind == "new_expression":
            callee = dotted_name(node.child_by_field_name("constructor"))
            references.add(ReferenceKind.CALL, parent, callee, node)
        elif (
            kind == "assignment_expression"
            and parent_kind is SymbolKind.METHOD
            and parent is not None
            and "." in parent
        ):
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            if (
                left is not None
                and left.type == "member_expression"
                and dotted_name(left.child_by_field_name("object")) == "this"
                and right is not None
                and right.type == "new_expression"
            ):  # this.repo = new Repo()
                owner = parent.rsplit(".", 1)[0]
                attribute = text(left.child_by_field_name("property"))
                constructed = dotted_name(right.child_by_field_name("constructor"))
                if attribute and constructed:
                    references.add(
                        ReferenceKind.ATTRIBUTE, f"{owner}.{attribute}", constructed, node
                    )
        elif kind in ("jsx_opening_element", "jsx_self_closing_element"):
            component = dotted_name(node.child_by_field_name("name"))
            if component and (component[0].isupper() or "." in component):
                references.add(ReferenceKind.RENDER, parent, component, node)

        symbol: CodeSymbol | None = None
        body: ts.Node | None = None
        if kind in _DECLARATION_KINDS:
            body = node.child_by_field_name("body")
            symbol = _make(node, _DECLARATION_KINDS[kind], parent, source, body)
        elif kind in _METHOD_TYPES and parent_kind is SymbolKind.CLASS:
            body = node.child_by_field_name("body")
            symbol = _make(node, SymbolKind.METHOD, parent, source, body)
            if symbol is not None and symbol.name == "constructor" and parent is not None:
                for name, type_name, param in _parameter_properties(node):
                    references.add(ReferenceKind.ATTRIBUTE, f"{parent}.{name}", type_name, param)
        elif kind == "public_field_definition" and parent_kind is SymbolKind.CLASS:
            value = node.child_by_field_name("value")
            if value is not None and value.type in _FUNCTION_VALUES:
                body = value.child_by_field_name("body")
                symbol = _make(node, SymbolKind.METHOD, parent, source, body)
            elif parent is not None:  # repo: Repo;  repo = new Repo();
                field_name = text(node.child_by_field_name("name"))
                declared = _annotation_type(node.child_by_field_name("type"))
                if declared is None and value is not None and value.type == "new_expression":
                    declared = dotted_name(value.child_by_field_name("constructor"))
                if field_name and declared:
                    references.add(
                        ReferenceKind.ATTRIBUTE, f"{parent}.{field_name}", declared, node
                    )
        elif kind == "variable_declarator":
            name_node = node.child_by_field_name("name")
            value, wrappers = _unwrap(node.child_by_field_name("value"))
            if (
                value is not None
                and value.type in _FUNCTION_VALUES
                and name_node is not None
                and name_node.type == "identifier"
            ):
                body = value.child_by_field_name("body")
                # Span and signature start at `const`/`let` for a readable header.
                declaration = node.parent if node.parent is not None else node
                symbol = _make(
                    declaration, SymbolKind.FUNCTION, parent, source, body, name_node=name_node
                )
                # Don't re-visit the declarator's own children except the function body.
                if symbol is not None:
                    symbols.append(symbol)
                    for wrapper in wrappers:  # observer(...), forwardRef(...), memo(...)
                        callee = dotted_name(wrapper.child_by_field_name("function"))
                        references.add(ReferenceKind.CALL, symbol.qualified_name, callee, wrapper)
                    push_body(body, symbol)
                    continue
            holder = node.parent
            keyword = holder.child(0) if holder is not None else None
            if (
                parent is None
                and value is not None
                and name_node is not None
                and name_node.type == "identifier"
                and holder is not None
                and holder.type == "lexical_declaration"
                and keyword is not None
                and keyword.type == "const"
                and is_constant_name(text(name_node))
            ):
                symbols.append(constant_symbol(text(name_node), None, holder, node, source))

        if symbol is None:
            push_children(node, parent, parent_kind)
            continue
        if symbol.kind in (SymbolKind.CLASS, SymbolKind.INTERFACE):
            for base in _bases(node):
                references.add(ReferenceKind.INHERIT, symbol.qualified_name, _type_name(base), base)
        symbols.append(symbol)
        push_body(body, symbol)

    symbols.sort(key=lambda s: (s.start_line, s.qualified_name))
    imports.sort(key=lambda i: i.line)
    return ParsedFile(
        status=ParseStatus.PARSED,
        symbols=symbols,
        imports=imports,
        references=references.result(),
        import_spans=sorted(import_spans),
    )


def _unwrap(value: ts.Node | None) -> tuple[ts.Node | None, list[ts.Node]]:
    """``observer(forwardRef((props, ref) => …))`` → the inner function and its wrappers."""
    wrappers: list[ts.Node] = []
    for _ in range(3):
        if value is None or value.type != "call_expression":
            break
        arguments = value.child_by_field_name("arguments")
        inner = [
            a for a in (arguments.named_children if arguments else [])
            if a.type in _FUNCTION_VALUES or a.type == "call_expression"
        ]  # fmt: skip
        if len(inner) != 1:
            break
        wrappers.append(value)
        value = inner[0]
    if value is not None and value.type in _FUNCTION_VALUES:
        return value, wrappers
    return value, []


def _parameter_properties(method: ts.Node) -> list[tuple[str, str, ts.Node]]:
    """``constructor(private repo: Repo)``: parameters that declare attributes."""
    found: list[tuple[str, str, ts.Node]] = []
    params = method.child_by_field_name("parameters")
    for param in params.named_children if params is not None else []:
        if not any(c.type in ("accessibility_modifier", "readonly") for c in param.children):
            continue
        name = dotted_name(param.child_by_field_name("pattern"))
        type_name = _annotation_type(param.child_by_field_name("type"))
        if name and type_name:
            found.append((name, type_name, param))
    return found


def _annotation_type(annotation: ts.Node | None) -> str | None:
    """``: Repo`` / ``: ns.Repo`` / ``: Repo<T>`` / ``: Repo | null`` → the type's name."""
    if annotation is None or not annotation.named_children:
        return None
    node = annotation.named_children[0]
    if node.type == "union_type":
        names = [
            n for c in node.named_children
            if (n := _annotation_type_node(c)) and n not in ("null", "undefined")
        ]  # fmt: skip
        return names[0] if len(names) == 1 else None
    return _annotation_type_node(node)


def _annotation_type_node(node: ts.Node) -> str | None:
    if node.type == "union_type":
        return None
    if node.type in ("literal_type", "predefined_type"):
        return text(node)
    return _type_name(node)


def _bases(node: ts.Node) -> list[ts.Node]:
    """Base-type nodes of a class (extends/implements) or interface (extends)."""
    bases: list[ts.Node] = []
    for child in node.named_children:
        if child.type == "class_heritage":
            clauses = child.named_children
            if not any(c.type in ("extends_clause", "implements_clause") for c in clauses):
                bases.extend(clauses)  # JavaScript grammar: `extends <expression>` directly
            for clause in clauses:
                if clause.type == "extends_clause":
                    bases.extend(clause.children_by_field_name("value"))
                elif clause.type == "implements_clause":
                    bases.extend(clause.named_children)
        elif child.type == "extends_type_clause":
            bases.extend(child.children_by_field_name("type"))
    return bases


def _type_name(node: ts.Node) -> str | None:
    if node.type == "generic_type":
        return dotted_name(node.child_by_field_name("name"))
    return dotted_name(node)


def _make(
    node: ts.Node,
    kind: SymbolKind,
    parent: str | None,
    source: bytes,
    body: ts.Node | None,
    name_node: ts.Node | None = None,
) -> CodeSymbol | None:
    name = text(name_node or node.child_by_field_name("name"))
    if not name:
        return None
    # Exported declarations start at `export` so spans and JSDoc lookup include it.
    exported = node.parent is not None and node.parent.type == "export_statement"
    anchor = node.parent if exported and node.parent is not None else node
    return CodeSymbol(
        kind=kind,
        name=name,
        qualified_name=f"{parent}.{name}" if parent else name,
        parent=parent,
        start_line=anchor.start_point.row + 1,
        end_line=node.end_point.row + 1,
        signature=header(source, anchor, body),  # no body (type alias): whole declaration
        doc=_jsdoc(anchor),
        content_hash=span_hash(source, anchor.start_byte, node.end_byte),
    )


def _jsdoc(node: ts.Node) -> str | None:
    """First line of a ``/** … */`` comment immediately preceding ``node``."""
    previous = node.prev_named_sibling
    if previous is None or previous.type != "comment":
        return None
    if previous.end_point.row < node.start_point.row - 1:
        return None  # separated by a blank line: not attached
    raw = text(previous)
    if not raw.startswith("/**"):
        return None
    lines = [line.strip().lstrip("*").strip() for line in raw[3:-2].splitlines()]
    return first_line("\n".join(line for line in lines if not line.startswith("@")))


def _string_value(node: ts.Node | None) -> str | None:
    if node is None or node.type != "string":
        return None
    return "".join(text(c) for c in node.named_children if c.type == "string_fragment")


def _es_imports(node: ts.Node) -> list[ImportRef]:
    module = _string_value(node.child_by_field_name("source"))
    if module is None:
        return []
    line = node.start_point.row + 1
    clause = next((c for c in node.named_children if c.type == "import_clause"), None)
    if clause is None:
        return [ImportRef(module=module, name=None, alias=None, line=line)]  # side effect
    refs: list[ImportRef] = []
    for part in clause.named_children:
        if part.type == "identifier":
            refs.append(ImportRef(module=module, name="default", alias=text(part), line=line))
        elif part.type == "namespace_import":
            alias = next((text(c) for c in part.named_children if c.type == "identifier"), None)
            refs.append(ImportRef(module=module, name="*", alias=alias, line=line))
        elif part.type == "named_imports":
            refs.extend(_specifiers(part, "import_specifier", module, line))
    return refs


def _reexports(node: ts.Node) -> list[ImportRef]:
    module = _string_value(node.child_by_field_name("source"))
    if module is None:
        return []
    line = node.start_point.row + 1
    clause = next((c for c in node.named_children if c.type == "export_clause"), None)
    if clause is None:
        return [ImportRef(module=module, name="*", alias=None, line=line)]  # export * from
    return _specifiers(clause, "export_specifier", module, line)


def _specifiers(container: ts.Node, spec_type: str, module: str, line: int) -> list[ImportRef]:
    refs = []
    for spec in container.named_children:
        if spec.type == spec_type:
            alias_node = spec.child_by_field_name("alias")
            refs.append(
                ImportRef(
                    module=module,
                    name=text(spec.child_by_field_name("name")),
                    alias=text(alias_node) if alias_node is not None else None,
                    line=line,
                )
            )
    return refs


def _call_import(node: ts.Node) -> ImportRef | None:
    """``require("x")`` or dynamic ``import("x")`` with a string literal."""
    function = node.child_by_field_name("function")
    if function is None or not (
        (function.type == "identifier" and text(function) == "require") or function.type == "import"
    ):
        return None
    arguments = node.child_by_field_name("arguments")
    first = arguments.named_children[0] if arguments and arguments.named_children else None
    module = _string_value(first)
    if module is None:
        return None
    alias = None
    holder = node.parent
    if holder is not None and holder.type == "variable_declarator":
        name_node = holder.child_by_field_name("name")
        if name_node is not None and name_node.type == "identifier":
            alias = text(name_node)
    return ImportRef(module=module, name=None, alias=alias, line=node.start_point.row + 1)
