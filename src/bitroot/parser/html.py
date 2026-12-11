"""HTML extractor: page title, headed sections and their text (ADR 0071).

Static sites keep their content in ``.html`` files, so without this a briefing could
only point at the site's scripts. Rules:
- The ``<title>`` is a SECTION spanning the whole file.
- Each ``<h1>`` to ``<h6>`` starts a SECTION named by its text that runs to the line
  before the next heading of the same or a higher level. Its signature is the
  section's visible text, collapsed, so prompts can match words in the body
  ("Pro plan", "Rs 499"). Elements with an ``id`` are not separate symbols.
- ``<script src>`` and ``<link rel=stylesheet href>`` are imports.
Script and style bodies are never treated as text. Uses only the standard library.
"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser

from bitroot.domain.models import CodeSymbol, ImportRef, ParsedFile, ParseStatus, SymbolKind

VERSION = 1
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_SKIP = {"script", "style", "template", "noscript"}
_MAX_SIG = 240


def _collapse(value: str, limit: int = _MAX_SIG) -> str:
    v = re.sub(r"\s+", " ", value).strip()
    return v if len(v) <= limit else v[: limit - 1] + "…"


class _Walker(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str | None = None
        self.heads: list[tuple[int, int, str]] = []  # (line, level, name)
        self.text: list[tuple[int, str]] = []  # (line, text)
        self.imports: list[ImportRef] = []
        self._skip = 0
        self._in: str | None = None  # "title" or a heading tag
        self._buf: list[str] = []
        self._start = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        line = self.getpos()[0]
        if tag == "script" and a.get("src"):
            self.imports.append(ImportRef(str(a["src"]), None, None, line))
        if tag == "link" and "stylesheet" in (a.get("rel") or "") and a.get("href"):
            self.imports.append(ImportRef(str(a["href"]), None, None, line))
        if tag in _SKIP:
            self._skip += 1
        elif tag == "title" or tag in _HEADINGS:
            self._in, self._buf, self._start = tag, [], line

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag == self._in:
            name = _collapse("".join(self._buf), 120)
            if name:
                if tag == "title":
                    self.title = name
                else:
                    self.heads.append((self._start, _HEADINGS[tag], name))
            self._in = None

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._in:
            self._buf.append(data)
        if data.strip():
            self.text.append((self.getpos()[0], data))


def parse_html(path: str, source: bytes) -> ParsedFile:
    del path
    try:
        doc = source.decode("utf-8", errors="replace")
        w = _Walker()
        w.feed(doc)
        w.close()
    except Exception as exc:  # html.parser is lenient; this is a last resort
        return ParsedFile(status=ParseStatus.FAILED, error=str(exc))
    lines = doc.splitlines() or [""]
    last = len(lines)

    def span(a: int, b: int) -> tuple[str, str]:
        body = " ".join(t for ln, t in w.text if a <= ln <= b)
        raw = "\n".join(lines[a - 1 : b]).encode()
        return _collapse(body), hashlib.sha256(raw).hexdigest()

    symbols: list[CodeSymbol] = []
    if w.title:
        sig, h = span(1, last)
        symbols.append(
            CodeSymbol(SymbolKind.SECTION, w.title, w.title, None, 1, last, sig, None, h)
        )
    seen: dict[str, int] = {}
    for i, (line, level, name) in enumerate(w.heads):
        end = last
        for nline, nlevel, _ in w.heads[i + 1 :]:
            if nlevel <= level:
                end = max(line, nline - 1)
                break
        n = seen.get(name, 0)
        seen[name] = n + 1
        qual = name if n == 0 else f"{name} ({n + 1})"
        sig, h = span(line, end)
        symbols.append(CodeSymbol(SymbolKind.SECTION, name, qual, None, line, end, sig, None, h))
    return ParsedFile(status=ParseStatus.PARSED, symbols=symbols, imports=w.imports)
