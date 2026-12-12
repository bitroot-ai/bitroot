"""Python extractor: classes, functions, methods and imports.

Rules:
- ``def`` directly in a class body is a METHOD; any other ``def`` is a FUNCTION,
  including nested ones (qualified as ``outer.inner``).
- Definitions inside ``if``/``try``/``with`` blocks are found (e.g. ``if TYPE_CHECKING``).
- Imports anywhere in the file are recorded, including inside functions.
- References: calls whose callee is a plain dotted name (``f()``, ``self.m()``,
  ``mod.Cls()``, ``Cls().m()``), decorators, and class bases (keyword arguments such
  as ``metaclass=`` are not bases). Each is attributed to the innermost enclosing
  symbol.
- Attribute types, so ``self.repo.save()`` can be followed: class-level annotations
  (``repo: Repo``), and in methods ``self.repo: Repo = …``, ``self.repo = Repo(…)`` and
  ``self.repo = repo`` where the parameter is annotated (``Optional[X]``/``X | None``
  unwrap to ``X``).
"""

from __future__ import annotations

import dataclasses

import tree_sitter as ts
import tree_sitter_python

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
from bitroot.parser.routes import python_routes

VERSION = 5  # 2: symbol content hashes; 3: references (calls, bases, attribute types); 4: routes;
# 5: module-level constants (ADR 0089)

_IMPORT_TYPES = frozenset({"import_statement", "import_from_statement", "future_import_statement"})


def parse_python(path: str, source: bytes) -> ParsedFile:
    def extract(root: ts.Node, src: bytes) -> ParsedFile:
        return dataclasses.replace(_extract(root, src), routes=python_routes(root, path))

    return run_extractor(source, parser_for(tree_sitter_python.language), extract)


def _extract(root: ts.Node, source: bytes) -> ParsedFile:
    symbols: list[CodeSymbol] = []
    imports: list[ImportRef] = []
    import_spans: list[tuple[int, int]] = []
    references = ReferenceCollector()
    defined: dict[str, CodeSymbol] = {}
    parameters: dict[str, dict[str, str]] = {}  # method -> annotated parameter types
    # (node, enclosing qualified name, enclosing kind)
    stack: list[tuple[ts.Node, str | None, SymbolKind | None]] = [
        (child, None, None) for child in reversed(root.named_children)
    ]
    while stack:
        node, parent, parent_kind = stack.pop()
        if node.type in _IMPORT_TYPES:
            imports.extend(_imports(node))
            import_spans.append((node.start_point.row + 1, node.end_point.row + 1))
            continue

        if node.type == "call":
            callee = callee_name(node.child_by_field_name("function"))
            references.add(ReferenceKind.CALL, parent, callee, node)
        elif node.type == "assignment" and parent is not None:
            attribute = _attribute_type(node, parent, parent_kind, defined, parameters)
            if attribute is not None:
                references.add(ReferenceKind.ATTRIBUTE, attribute[0], attribute[1], node)
        elif node.type == "decorator":
            expression = node.named_children[0] if node.named_children else None
            if expression is not None and expression.type == "call":
                expression = expression.child_by_field_name("function")
            references.add(ReferenceKind.CALL, parent, dotted_name(expression), node)
            arguments = node.named_children[0] if node.named_children else None
            if arguments is not None and arguments.type == "call":
                stack.append(
                    (arguments.child_by_field_name("arguments") or arguments, parent, parent_kind)
                )
            continue

        if parent is None and node.type == "expression_statement" and node.named_children:
            assignment = node.named_children[0]
            left = (
                assignment.child_by_field_name("left") if assignment.type == "assignment" else None
            )
            name = text(left) if left is not None and left.type == "identifier" else None
            if is_constant_name(name):
                assert name is not None
                symbols.append(constant_symbol(name, None, node, assignment, source))

        definition = node
        if node.type == "decorated_definition":
            definition = node.child_by_field_name("definition") or node
            # Decorators belong to what they decorate: "handler uses login_required".
            name = text(definition.child_by_field_name("name"))
            owner = (f"{parent}.{name}" if parent else name) if name else parent
            stack.extend(
                (c, owner, parent_kind)
                for c in reversed(node.named_children)
                if c.type == "decorator"
            )
        if definition.type in ("class_definition", "function_definition"):
            symbol = _symbol(definition, node, source, parent, parent_kind)
            if symbol is not None:
                symbols.append(symbol)
                defined.setdefault(symbol.qualified_name, symbol)
                if symbol.kind is SymbolKind.METHOD:
                    parameters[symbol.qualified_name] = _parameter_types(definition)
                bases = definition.child_by_field_name("superclasses")
                if bases is not None:
                    for base in bases.named_children:
                        references.add(
                            ReferenceKind.INHERIT, symbol.qualified_name, dotted_name(base), base
                        )
                        if base.type != "keyword_argument":
                            stack.append((base, parent, parent_kind))
                body = definition.child_by_field_name("body")
                if body is not None:
                    stack.extend(
                        (c, symbol.qualified_name, symbol.kind)
                        for c in reversed(body.named_children)
                    )
                continue

        stack.extend((c, parent, parent_kind) for c in reversed(node.named_children))

    symbols.sort(key=lambda s: (s.start_line, s.qualified_name))
    imports.sort(key=lambda i: i.line)
    return ParsedFile(
        status=ParseStatus.PARSED,
        symbols=symbols,
        imports=imports,
        references=references.result(),
        import_spans=sorted(import_spans),
    )


def _symbol(
    node: ts.Node,
    span: ts.Node,  # the decorated_definition when decorated, so lines include decorators
    source: bytes,
    parent: str | None,
    parent_kind: SymbolKind | None,
) -> CodeSymbol | None:
    name = text(node.child_by_field_name("name"))
    if not name:
        return None  # unrecoverable syntax error in the header
    if node.type == "class_definition":
        kind = SymbolKind.CLASS
    elif parent_kind is SymbolKind.CLASS:
        kind = SymbolKind.METHOD
    else:
        kind = SymbolKind.FUNCTION
    body = node.child_by_field_name("body")
    return CodeSymbol(
        kind=kind,
        name=name,
        qualified_name=f"{parent}.{name}" if parent else name,
        parent=parent,
        start_line=span.start_point.row + 1,
        end_line=span.end_point.row + 1,
        signature=header(source, node, body),
        doc=_docstring(body),
        content_hash=span_hash(source, span.start_byte, span.end_byte),
    )


def _parameter_types(definition: ts.Node) -> dict[str, str]:
    types: dict[str, str] = {}
    params = definition.child_by_field_name("parameters")
    for param in params.named_children if params is not None else []:
        if param.type not in ("typed_parameter", "typed_default_parameter"):
            continue
        name_node = param.child_by_field_name("name") or next(
            (c for c in param.named_children if c.type == "identifier"), None
        )
        annotation = _annotation(param.child_by_field_name("type"))
        if name_node is not None and annotation:
            types[text(name_node)] = annotation
    return types


def _attribute_type(
    node: ts.Node,
    parent: str,
    parent_kind: SymbolKind | None,
    defined: dict[str, CodeSymbol],
    parameters: dict[str, dict[str, str]],
) -> tuple[str, str] | None:
    """(``Class.attr``, type name) for an assignment that declares an attribute's type."""
    left = node.child_by_field_name("left")
    if left is None:
        return None
    annotation = _annotation(node.child_by_field_name("type"))
    if parent_kind is SymbolKind.CLASS:  # class body: `repo: Repo` / `repo: Repo = …`
        if left.type == "identifier" and annotation:
            return f"{parent}.{text(left)}", annotation
        return None
    method = defined.get(parent)
    if parent_kind is not SymbolKind.METHOD or method is None or method.parent is None:
        return None
    if left.type != "attribute" or dotted_name(left.child_by_field_name("object")) != "self":
        return None
    attribute = text(left.child_by_field_name("attribute"))
    right = node.child_by_field_name("right")
    if not annotation and right is not None:
        if right.type == "identifier":
            annotation = parameters.get(parent, {}).get(text(right))
        elif right.type == "call":
            annotation = dotted_name(right.child_by_field_name("function"))  # Repo(...)
    if not attribute or not annotation:
        return None
    return f"{method.parent}.{attribute}", annotation


_WRAPPER_TYPES = frozenset({"Optional", "Annotated", "Final", "ClassVar", "typing.Optional"})


def _annotation(node: ts.Node | None) -> str | None:
    """The class an annotation names: ``Repo``, ``mod.Repo``, ``"Repo"``,
    ``Repo | None``, ``Optional[Repo]``. None for anything else."""
    if node is None:
        return None
    if node.type == "type":
        return _annotation(node.named_children[0]) if node.named_children else None
    if node.type == "string":
        value = "".join(text(c) for c in node.named_children if c.type == "string_content")
        return value if value.replace(".", "").replace("_", "").isalnum() else None
    if node.type in ("identifier", "attribute"):
        return dotted_name(node)
    if node.type == "binary_operator":
        sides = [node.child_by_field_name("left"), node.child_by_field_name("right")]
        names = [n for side in sides if (n := _annotation(side)) and n != "None"]
        return names[0] if len(names) == 1 else None
    if node.type == "generic_type":
        name = text(node.named_children[0]) if node.named_children else ""
        if name in _WRAPPER_TYPES:
            inner = _first_descendant(node, "type")
            return _annotation(inner)
    return None


def _first_descendant(node: ts.Node, node_type: str) -> ts.Node | None:
    queue = list(node.named_children)
    while queue:
        current = queue.pop(0)
        if current.type == node_type:
            return current
        queue.extend(current.named_children)
    return None


def _docstring(body: ts.Node | None) -> str | None:
    if body is None or not body.named_children:
        return None
    first = body.named_children[0]
    if first.type != "expression_statement" or not first.named_children:
        return None
    string = first.named_children[0]
    if string.type != "string":
        return None
    content = "".join(text(c) for c in string.named_children if c.type == "string_content")
    return first_line(content)


def _imports(node: ts.Node) -> list[ImportRef]:
    line = node.start_point.row + 1
    if node.type == "import_statement":
        # import a.b, c as d
        refs = []
        for child in node.children_by_field_name("name"):
            module, alias = _dotted_with_alias(child)
            refs.append(ImportRef(module=module, name=None, alias=alias, line=line))
        return refs

    if node.type == "future_import_statement":
        module = "__future__"
    else:
        module = text(node.child_by_field_name("module_name"))
    if any(c.type == "wildcard_import" for c in node.named_children):
        return [ImportRef(module=module, name="*", alias=None, line=line)]
    refs = []
    for child in node.children_by_field_name("name"):
        name, alias = _dotted_with_alias(child)
        refs.append(ImportRef(module=module, name=name, alias=alias, line=line))
    return refs


def _dotted_with_alias(node: ts.Node) -> tuple[str, str | None]:
    if node.type == "aliased_import":
        return text(node.child_by_field_name("name")), text(node.child_by_field_name("alias"))
    return text(node), None
