from __future__ import annotations

import textwrap

from bitroot.domain.models import ImportRef, ParseStatus, SymbolKind
from bitroot.parser import get_parser, supported_languages
from bitroot.parser.python import parse_python


def parse(code: str):  # type: ignore[no-untyped-def]
    return parse_python("m.py", textwrap.dedent(code).lstrip().encode())


def summary(code: str) -> list[tuple[str, str, int, int]]:
    return [(s.kind.value, s.qualified_name, s.start_line, s.end_line) for s in parse(code).symbols]


def test_registry_covers_supported_languages() -> None:
    assert supported_languages() == ["go", "html", "javascript", "python", "typescript"]
    assert get_parser("dart") is None
    assert get_parser(None) is None


def test_classes_methods_and_nested_functions() -> None:
    code = """
        class A(Base):
            def m(self):
                def inner():
                    pass
            class Nested:
                def deep(self): ...
        def top():
            pass
    """
    assert summary(code) == [
        ("class", "A", 1, 6),
        ("method", "A.m", 2, 4),
        ("function", "A.m.inner", 3, 4),
        ("class", "A.Nested", 5, 6),
        ("method", "A.Nested.deep", 6, 6),
        ("function", "top", 7, 8),
    ]
    assert parse(code).status is ParseStatus.PARSED


def test_decorators_are_part_of_the_span() -> None:
    code = """
        @dataclass
        class A:
            @property
            def p(self): ...
    """
    assert summary(code) == [("class", "A", 1, 4), ("method", "A.p", 3, 4)]


def test_conditional_definitions_are_found() -> None:
    code = """
        if TYPE_CHECKING:
            def typed(): ...
        try:
            def fast(): ...
        except ImportError:
            def fast(): ...
    """
    names = [s.qualified_name for s in parse(code).symbols]
    assert names == ["typed", "fast", "fast"]  # duplicates are real facts, kept


def test_signature_and_docstring() -> None:
    code = '''
        async def fetch(
            url: str,
            timeout: float = 1.0,
        ) -> bytes:
            """Fetch a URL.

            Details here.
            """
    '''
    (symbol,) = parse(code).symbols
    assert symbol.signature == "async def fetch(url: str, timeout: float = 1.0) -> bytes"
    assert symbol.doc == "Fetch a URL."


def test_no_docstring_when_first_statement_is_not_a_string() -> None:
    (symbol,) = parse("def f():\n    x = 'not a docstring'\n").symbols
    assert symbol.doc is None


def test_imports_of_every_form() -> None:
    code = """
        from __future__ import annotations
        import os, a.b as c
        from ..pkg import x as y, z
        from . import sibling
        from m import *
        def f():
            import json
    """
    assert parse(code).imports == [
        ImportRef("__future__", "annotations", None, 1),
        ImportRef("os", None, None, 2),
        ImportRef("a.b", None, "c", 2),
        ImportRef("..pkg", "x", "y", 3),
        ImportRef("..pkg", "z", None, 3),
        ImportRef(".", "sibling", None, 4),
        ImportRef("m", "*", None, 5),
        ImportRef("json", None, None, 7),
    ]


def test_syntax_errors_give_partial_results() -> None:
    result = parse("""
        def ok():
            pass
        def broken(:
            pass
        class AfterError:
            pass
    """)
    assert result.status is ParseStatus.PARTIAL
    assert result.error == "syntax errors present"
    assert "ok" in [s.name for s in result.symbols]


def test_empty_and_non_utf8_input() -> None:
    assert parse_python("e.py", b"").status is ParseStatus.PARSED
    latin1 = "def caf\xe9(): pass\n".encode("latin-1")
    result = parse_python("l.py", latin1)
    assert result.status in (ParseStatus.PARSED, ParseStatus.PARTIAL)


def test_deeply_nested_code_does_not_recurse() -> None:
    depth = 400
    code = "".join("    " * i + f"def f{i}():\n" for i in range(depth)) + "    " * depth + "pass\n"
    symbols = parse_python("deep.py", code.encode()).symbols
    assert len(symbols) == depth
    assert symbols[-1].kind is SymbolKind.FUNCTION


def test_module_level_constants() -> None:
    result = parse("""
        PRICING = {"starter": 9, "team": 29}
        _CACHE_TTL = 60
        x = 1
        Foo = 2
        A: int = 3

        def f():
            LOCAL = 1

        class C:
            LIMIT = 5
    """)
    constants = [s for s in result.symbols if s.kind is SymbolKind.CONSTANT]
    assert [(s.name, s.start_line) for s in constants] == [("PRICING", 1), ("_CACHE_TTL", 2)]
    assert constants[0].signature == 'PRICING = {"starter": 9, "team": 29}'
