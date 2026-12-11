"""Map language ids (from the scanner) to parsers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from bitroot.domain.models import ParsedFile
from bitroot.parser import go, html, python, typescript


@dataclass(frozen=True, slots=True)
class LanguageParser:
    language: str
    version: int
    parse: Callable[[str, bytes], ParsedFile]  # (relative path, source bytes)


_PARSERS: dict[str, LanguageParser] = {
    p.language: p
    for p in (
        LanguageParser("python", python.VERSION, python.parse_python),
        LanguageParser("typescript", typescript.VERSION, typescript.parse_typescript),
        LanguageParser("javascript", typescript.VERSION, typescript.parse_javascript),
        LanguageParser("go", go.VERSION, go.parse_go),
        LanguageParser("html", html.VERSION, html.parse_html),
    )
}


def get_parser(language: str | None) -> LanguageParser | None:
    return _PARSERS.get(language) if language else None


def supported_languages() -> list[str]:
    return sorted(_PARSERS)
