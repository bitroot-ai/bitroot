"""Go extractor: functions, methods, types and imports (ADR 0022).

Rules:
- ``func F`` is a FUNCTION; ``func (r *T) M`` is a METHOD qualified ``T.M`` with parent
  ``T`` (the type may be declared in another file of the same package).
- ``type T struct`` is a CLASS, ``type T interface`` an INTERFACE, any other type
  declaration a TYPE. Doc comments are the ``//`` lines directly above a declaration.
- Imports keep the path as written; the alias, if any, is recorded (``_`` and ``.``
  included, so resolution can treat them specially).
- References: calls whose callee is a plain name or selector chain (``f()``,
  ``pkg.F()``, ``x.y.M()``, ``F[int]()``). Calls on the method receiver are written
  ``self.M`` so resolution knows they target the receiver's own type.
"""

from __future__ import annotations

import dataclasses

import tree_sitter as ts
import tree_sitter_go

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
    collapse,
    header,
    parser_for,
    run_extractor,
    span_hash,
    text,
)
from bitroot.parser.routes import go_routes

VERSION = 2  # 2: HTTP routes

_TYPE_KINDS = {"struct_type": SymbolKind.CLASS, "interface_type": SymbolKind.INTERFACE}


def parse_go(path: str, source: bytes) -> ParsedFile:
    def extract(root: ts.Node, src: bytes) -> ParsedFile:
        return dataclasses.replace(_extract(root, src), routes=go_routes(root))

    return run_extractor(source, parser_for(tree_sitter_go.language), extract)


def _extract(root: ts.Node, source: bytes) -> ParsedFile:
    symbols: list[CodeSymbol] = []
    imports: list[ImportRef] = []
    import_spans: list[tuple[int, int]] = []
    references = ReferenceCollector()
    for node in root.named_children:
        if node.type == "import_declaration":
            imports.extend(_imports(node))
            import_spans.append((node.start_point.row + 1, node.end_point.row + 1))
        elif node.type == "function_declaration":
            symbol = _function(node, source, None)
            if symbol is not None:
                symbols.append(symbol)
                _calls(node.child_by_field_name("body"), symbol.qualified_name, None, references)
        elif node.type == "method_declaration":
            receiver_type, receiver_name = _receiver(node)
            symbol = _function(node, source, receiver_type)
            if symbol is not None:
                symbols.append(symbol)
                _calls(
                    node.child_by_field_name("body"),
                    symbol.qualified_name,
                    receiver_name,
                    references,
                )
        elif node.type == "type_declaration":
            symbols.extend(_types(node, source))
        elif node.type in ("var_declaration", "const_declaration"):
            _calls(node, None, None, references)
    return ParsedFile(
        status=ParseStatus.PARSED,
        symbols=symbols,
        imports=imports,
        references=references.result(),
        import_spans=import_spans,
    )


def _imports(node: ts.Node) -> list[ImportRef]:
    found: list[ImportRef] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type == "import_spec":
            path = text(current.child_by_field_name("path")).strip('"`')
            name = current.child_by_field_name("name")
            if path:
                found.append(ImportRef(path, None, text(name) or None, current.start_point.row + 1))
        else:
            stack.extend(reversed(current.named_children))
    return sorted(found, key=lambda r: r.line)


def _doc(node: ts.Node) -> str | None:
    """The ``//`` comment block directly above ``node``, first line only."""
    lines: list[str] = []
    prev = node.prev_named_sibling
    row = node.start_point.row
    while prev is not None and prev.type == "comment" and prev.end_point.row == row - 1:
        lines.insert(0, text(prev))
        row = prev.start_point.row
        prev = prev.prev_named_sibling
    for line in lines:
        stripped = line.removeprefix("//").strip()
        if stripped:
            return collapse(stripped)
    return None


def _receiver(node: ts.Node) -> tuple[str | None, str | None]:
    """(type name, variable name) of a method receiver: ``(c *Cart[T])`` → (Cart, c)."""
    receiver = node.child_by_field_name("receiver")
    if receiver is None:
        return None, None
    for param in receiver.named_children:
        if param.type != "parameter_declaration":
            continue
        kind = param.child_by_field_name("type")
        while kind is not None and kind.type in ("pointer_type", "generic_type"):
            kind = kind.child_by_field_name("type") or (
                kind.named_children[0] if kind.named_children else None
            )
        name = param.child_by_field_name("name")
        return (text(kind) or None, text(name) or None)
    return None, None


def _function(node: ts.Node, source: bytes, receiver: str | None) -> CodeSymbol | None:
    name = text(node.child_by_field_name("name"))
    if not name:
        return None
    body = node.child_by_field_name("body")
    method = node.type == "method_declaration"
    if method and not receiver:
        return None
    return CodeSymbol(
        kind=SymbolKind.METHOD if method else SymbolKind.FUNCTION,
        name=name,
        qualified_name=f"{receiver}.{name}" if method else name,
        parent=receiver if method else None,
        start_line=node.start_point.row + 1,
        end_line=node.end_point.row + 1,
        signature=header(source, node, body),
        doc=_doc(node),
        content_hash=span_hash(source, node.start_byte, node.end_byte),
    )


def _types(node: ts.Node, source: bytes) -> list[CodeSymbol]:
    specs = [c for c in node.named_children if c.type in ("type_spec", "type_alias")]
    for group in node.named_children:
        if group.type == "type_spec_list":  # type ( A struct{}; B int )
            specs += [c for c in group.named_children if c.type in ("type_spec", "type_alias")]
    out: list[CodeSymbol] = []
    single = len(specs) == 1
    for spec in specs:
        name = text(spec.child_by_field_name("name"))
        if not name:
            continue
        kind_node = spec.child_by_field_name("type")
        kind = _TYPE_KINDS.get(kind_node.type if kind_node else "", SymbolKind.TYPE)
        outer = node if single else spec
        out.append(
            CodeSymbol(
                kind=kind,
                name=name,
                qualified_name=name,
                parent=None,
                start_line=outer.start_point.row + 1,
                end_line=outer.end_point.row + 1,
                signature=collapse(f"type {name} {_type_label(kind_node)}"),
                doc=_doc(outer),
                content_hash=span_hash(source, outer.start_byte, outer.end_byte),
            )
        )
    return out


def _type_label(node: ts.Node | None) -> str:
    if node is None:
        return ""
    if node.type == "struct_type":
        return "struct"
    if node.type == "interface_type":
        return "interface"
    return text(node)


def _callee(node: ts.Node | None, receiver: str | None) -> str | None:
    """``pkg.F`` / ``x.y.M`` / ``F`` for plain chains; None for anything computed."""
    if node is None:
        return None
    if node.type in ("generic_type", "index_expression"):  # F[int]()
        inner = node.child_by_field_name("type") or node.child_by_field_name("operand")
        return _callee(inner, receiver)
    if node.type in ("identifier", "type_identifier", "package_identifier"):
        name = text(node)
        return "self" if receiver and name == receiver else name or None
    if node.type == "selector_expression":
        head = _callee(node.child_by_field_name("operand"), receiver)
        field = text(node.child_by_field_name("field"))
        return f"{head}.{field}" if head and field else None
    return None


def _calls(
    node: ts.Node | None, source: str | None, receiver: str | None, refs: ReferenceCollector
) -> None:
    if node is None:
        return
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type == "call_expression":
            target = _callee(current.child_by_field_name("function"), receiver)
            if target and target != "self":
                refs.add(ReferenceKind.CALL, source, target, current)
        stack.extend(reversed(current.named_children))
