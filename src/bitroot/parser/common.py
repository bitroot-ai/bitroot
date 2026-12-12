"""Helpers shared by language extractors."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from functools import cache

import tree_sitter as ts

from bitroot.domain.models import (
    CodeReference,
    CodeSymbol,
    ParsedFile,
    ParseStatus,
    ReferenceKind,
    SymbolKind,
)

MAX_SIGNATURE_CHARS = 200
_WHITESPACE = re.compile(r"\s+")
_OPEN_SPACE = re.compile(r"([(\[<]) ")  # "( a" -> "(a"
_CLOSE_SPACE = re.compile(r",? ([)\]>])")  # "b, )" -> "b)"
_BODY_OPENER = re.compile(r"\s*(?:=>|[{:;])?\s*$")


@cache
def parser_for(language_capsule_factory: Callable[[], object]) -> ts.Parser:
    """One cached Parser per grammar (BitRoot parses on a single thread)."""
    return ts.Parser(ts.Language(language_capsule_factory()))


def text(node: ts.Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def collapse(value: str, limit: int = MAX_SIGNATURE_CHARS) -> str:
    value = _WHITESPACE.sub(" ", value).strip()
    value = _OPEN_SPACE.sub(r"\1", value)
    value = _CLOSE_SPACE.sub(r"\1", value)
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def header(source: bytes, node: ts.Node, stop: ts.Node | None) -> str:
    """Declaration text from ``node`` up to (not including) ``stop`` — usually the body —
    without the token that introduces the body (``:``, ``{``, ``=>``, ``;``)."""
    end = stop.start_byte if stop is not None else node.end_byte
    raw = source[node.start_byte : end].decode("utf-8", errors="replace")
    return collapse(_BODY_OPENER.sub("", raw))


_CONSTANT_NAME = re.compile(r"^_?[A-Z][A-Z0-9]*(_[A-Z0-9]+)*$")


def is_constant_name(name: str | None) -> bool:
    """UPPER_CASE names of two or more characters: the convention for constants."""
    return (
        name is not None and len(name.lstrip("_")) >= 2 and _CONSTANT_NAME.match(name) is not None
    )


def constant_symbol(
    name: str, parent: str | None, span: ts.Node, value: ts.Node, source: bytes
) -> CodeSymbol:
    """A module-level constant (ADR 0089). Its signature is the start of the declaration,
    so the words in its value (labels, keys, messages) are searchable."""
    raw = source[span.start_byte : value.end_byte].decode("utf-8", errors="replace")
    return CodeSymbol(
        kind=SymbolKind.CONSTANT,
        name=name,
        qualified_name=f"{parent}.{name}" if parent else name,
        parent=parent,
        start_line=span.start_point.row + 1,
        end_line=span.end_point.row + 1,
        signature=collapse(raw),
        content_hash=span_hash(source, span.start_byte, span.end_byte),
    )


def span_hash(source: bytes, start_byte: int, end_byte: int) -> str:
    """Identity of a symbol's source, independent of where it sits in the file."""
    return hashlib.sha256(source[start_byte:end_byte]).hexdigest()


def first_line(value: str) -> str | None:
    for line in value.splitlines():
        line = line.strip()
        if line:
            return collapse(line)
    return None


def run_extractor(
    source: bytes, parser: ts.Parser, extract: Callable[[ts.Node, bytes], ParsedFile]
) -> ParsedFile:
    """Parse ``source`` and extract facts; never raises for bad input."""
    try:
        tree = parser.parse(source)
        result = extract(tree.root_node, source)
    except Exception as exc:  # Tree-sitter or extractor bug: record, don't abort indexing
        return ParsedFile(status=ParseStatus.FAILED, error=f"{type(exc).__name__}: {exc}")
    if tree.root_node.has_error:
        return ParsedFile(
            status=ParseStatus.PARTIAL,
            symbols=result.symbols,
            imports=result.imports,
            references=result.references,
            routes=result.routes,
            error="syntax errors present",
            import_spans=result.import_spans,
        )
    return result


_NAME_PARTS = frozenset(
    {"identifier", "property_identifier", "type_identifier", "this", "self", "super"}
)
_CHAIN_TYPES = frozenset(
    {"attribute", "member_expression", "nested_type_identifier", "nested_identifier",
     "jsx_namespace_name"} | _NAME_PARTS
)  # fmt: skip


def dotted_name(node: ts.Node | None) -> str | None:
    """``a.b.c`` for a chain of plain names; None for anything computed (calls,
    subscripts, optional chaining on call results), which cannot be resolved statically."""
    if node is None:
        return None
    if node.type in _NAME_PARTS:
        return text(node) or None
    if node.type not in _CHAIN_TYPES:
        return None
    parts: list[str] = []
    for child in node.named_children:
        if child.type in ("type_arguments", "comment"):
            continue
        part = dotted_name(child)
        if part is None:
            return None
        parts.append(part)
    return ".".join(parts) if parts else None


_MEMBER_TYPES = frozenset({"attribute", "member_expression"})


def callee_name(node: ts.Node | None) -> str | None:
    """Like ``dotted_name``, plus one level of method-on-construction:
    ``Service().run`` → ``Service().run`` (resolved later as a method of ``Service``)."""
    name = dotted_name(node)
    if name is not None or node is None or node.type not in _MEMBER_TYPES:
        return name
    parts = [c for c in node.named_children if c.type != "comment"]
    if len(parts) != 2 or parts[0].type not in ("call", "call_expression"):
        return None
    constructed = dotted_name(parts[0].child_by_field_name("function"))
    member = dotted_name(parts[1])
    if constructed is None or member is None or "." in member:
        return None
    return f"{constructed}().{member}"


class ReferenceCollector:
    """Collects references, keeping the first occurrence of each (kind, source, target)."""

    def __init__(self) -> None:
        self._seen: dict[tuple[ReferenceKind, str | None, str], CodeReference] = {}

    def add(
        self, kind: ReferenceKind, source: str | None, target: str | None, node: ts.Node
    ) -> None:
        if not target:
            return
        key = (kind, source, target)
        if key not in self._seen:
            self._seen[key] = CodeReference(kind, source, target, node.start_point.row + 1)

    def result(self) -> list[CodeReference]:
        return sorted(self._seen.values(), key=lambda r: (r.line, r.kind, r.target))
