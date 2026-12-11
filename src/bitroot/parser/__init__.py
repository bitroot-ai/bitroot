"""Code Parser: extract declarations and imports from source with Tree-sitter.

Parsers are pure functions of (path, bytes) → ParsedFile. They never touch the
filesystem or storage. Each language has its own version number; bump it whenever
that extractor's output changes so previously parsed files are parsed again.
"""

from bitroot.parser.registry import LanguageParser, get_parser, supported_languages

__all__ = ["LanguageParser", "get_parser", "supported_languages"]
