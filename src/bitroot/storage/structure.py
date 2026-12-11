"""Persistence for parsed code structure: symbols, imports and per-file parse state."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from bitroot.domain.models import (
    CodeReference,
    CodeSymbol,
    ImportRef,
    ParsedFile,
    ParseStatus,
    ProjectRoute,
    ReferenceKind,
    SymbolKind,
)


@dataclass(frozen=True, slots=True)
class ParseState:
    """What the stored structure of a file describes."""

    language: str | None
    content_hash: str
    status: ParseStatus | None
    parser_version: int | None
    parsed_hash: str | None

    @property
    def is_stale(self) -> bool:
        return self.status is not None and self.parsed_hash != self.content_hash


class StructureRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def parse_states(self, project_id: str) -> dict[str, ParseState]:
        rows = self._conn.execute(
            "SELECT path, language, content_hash, parse_status, parser_version, parsed_hash "
            "FROM files WHERE project_id = ?",
            (project_id,),
        )
        return {r["path"]: _row_to_state(r) for r in rows}

    def parse_state(self, project_id: str, path: str) -> ParseState | None:
        row = self._conn.execute(
            "SELECT path, language, content_hash, parse_status, parser_version, parsed_hash "
            "FROM files WHERE project_id = ? AND path = ?",
            (project_id, path),
        ).fetchone()
        return _row_to_state(row) if row else None

    def replace(
        self,
        project_id: str,
        path: str,
        parsed: ParsedFile,
        parser_version: int,
        parsed_hash: str,
    ) -> None:
        """Swap a file's stored structure for a fresh parse. Call inside a transaction."""
        self._delete_facts(project_id, path)
        self._conn.executemany(
            "INSERT INTO symbols (project_id, path, kind, name, qualified_name, parent, "
            "start_line, end_line, signature, doc, content_hash) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                (project_id, path, s.kind.value, s.name, s.qualified_name, s.parent,
                 s.start_line, s.end_line, s.signature, s.doc, s.content_hash)
                for s in parsed.symbols
            ),
        )  # fmt: skip
        self._conn.executemany(
            "INSERT INTO imports (project_id, path, module, name, alias, line) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ((project_id, path, i.module, i.name, i.alias, i.line) for i in parsed.imports),
        )
        self._conn.executemany(
            "INSERT INTO code_references (project_id, path, kind, source, target, line) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                (project_id, path, r.kind.value, r.source, r.target, r.line)
                for r in parsed.references
            ),
        )
        self._conn.executemany(
            "INSERT INTO http_routes (project_id, path, method, route, handler, line, framework) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                (project_id, path, r.method, r.route, r.handler, r.line, r.framework)
                for r in parsed.routes
            ),
        )
        self._conn.execute(
            "UPDATE files SET parse_status = ?, parser_version = ?, parsed_hash = ?, "
            "parse_error = ? WHERE project_id = ? AND path = ?",
            (parsed.status.value, parser_version, parsed_hash, parsed.error, project_id, path),
        )

    def clear(self, project_id: str, path: str) -> None:
        """Forget structure for a file whose language no longer has a parser."""
        self._delete_facts(project_id, path)
        self._conn.execute(
            "UPDATE files SET parse_status = NULL, parser_version = NULL, parsed_hash = NULL, "
            "parse_error = NULL WHERE project_id = ? AND path = ?",
            (project_id, path),
        )

    # -- file words (what a file's content says, for search) ---------------------

    def word_hashes(self, project_id: str) -> dict[str, str]:
        """The content hash each file's stored words were read from."""
        rows = self._conn.execute(
            "SELECT path, content_hash FROM file_words WHERE project_id = ?", (project_id,)
        )
        return {r["path"]: r["content_hash"] for r in rows}

    def words_by_path(self, project_id: str, paths: Sequence[str] | None = None) -> dict[str, str]:
        sql = "SELECT path, words FROM file_words WHERE project_id = ?"
        found: dict[str, str] = {}
        for chunk in _chunks(paths):
            params: list[str] = [project_id]
            query = sql
            if chunk is not None:
                query += f" AND path IN ({', '.join('?' * len(chunk))})"
                params.extend(chunk)
            for r in self._conn.execute(query, params):
                found[r["path"]] = r["words"]
        return found

    def replace_words(self, project_id: str, path: str, content_hash: str, words: str) -> None:
        self._conn.execute(
            "INSERT INTO file_words (project_id, path, content_hash, words) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (project_id, path) DO UPDATE SET "
            "content_hash = excluded.content_hash, words = excluded.words",
            (project_id, path, content_hash, words),
        )

    def clear_words(self, project_id: str, path: str) -> None:
        self._conn.execute(
            "DELETE FROM file_words WHERE project_id = ? AND path = ?", (project_id, path)
        )

    def _delete_facts(self, project_id: str, path: str) -> None:
        self._conn.execute(
            "DELETE FROM symbols WHERE project_id = ? AND path = ?", (project_id, path)
        )
        self._conn.execute(
            "DELETE FROM imports WHERE project_id = ? AND path = ?", (project_id, path)
        )
        self._conn.execute(
            "DELETE FROM code_references WHERE project_id = ? AND path = ?", (project_id, path)
        )
        self._conn.execute(
            "DELETE FROM http_routes WHERE project_id = ? AND path = ?", (project_id, path)
        )

    def routes(self, project_id: str) -> list[ProjectRoute]:
        rows = self._conn.execute(
            "SELECT r.path, r.method, r.route, r.handler, r.line, r.framework, "
            "f.parsed_hash IS NOT f.content_hash AS stale "
            "FROM http_routes r JOIN files f ON f.project_id = r.project_id AND f.path = r.path "
            "WHERE r.project_id = ? ORDER BY r.path, r.line, r.id",
            (project_id,),
        )
        return [
            ProjectRoute(r["path"], r["method"], r["route"], r["handler"], r["line"],
                         r["framework"], bool(r["stale"]))
            for r in rows
        ]  # fmt: skip

    def symbols(self, project_id: str, path: str) -> list[CodeSymbol]:
        rows = self._conn.execute(
            "SELECT kind, name, qualified_name, parent, start_line, end_line, signature, doc, "
            "content_hash FROM symbols WHERE project_id = ? AND path = ? ORDER BY start_line, id",
            (project_id, path),
        )
        return [_row_to_symbol(r) for r in rows]

    def symbols_by_path(
        self, project_id: str, paths: Sequence[str] | None = None
    ) -> dict[str, list[CodeSymbol]]:
        """Symbols grouped by file, for every file (``paths=None``) or the given ones."""
        sql = (
            "SELECT path, kind, name, qualified_name, parent, start_line, end_line, "
            "signature, doc, content_hash FROM symbols WHERE project_id = ?"
        )
        grouped: dict[str, list[CodeSymbol]] = {}
        for chunk in _chunks(paths):
            params: list[str] = [project_id]
            query = sql
            if chunk is not None:
                query += f" AND path IN ({', '.join('?' * len(chunk))})"
                params.extend(chunk)
            for r in self._conn.execute(query + " ORDER BY path, start_line, id", params):
                grouped.setdefault(r["path"], []).append(_row_to_symbol(r))
        return grouped

    def import_modules_by_path(
        self, project_id: str, paths: Sequence[str] | None = None
    ) -> dict[str, list[str]]:
        sql = "SELECT path, module FROM imports WHERE project_id = ?"
        grouped: dict[str, list[str]] = {}
        for chunk in _chunks(paths):
            params: list[str] = [project_id]
            query = sql
            if chunk is not None:
                query += f" AND path IN ({', '.join('?' * len(chunk))})"
                params.extend(chunk)
            for r in self._conn.execute(query + " ORDER BY path, line, id", params):
                modules = grouped.setdefault(r["path"], [])
                if r["module"] not in modules:
                    modules.append(r["module"])
        return grouped

    def imports_by_path(self, project_id: str) -> dict[str, list[ImportRef]]:
        grouped: dict[str, list[ImportRef]] = {}
        rows = self._conn.execute(
            "SELECT path, module, name, alias, line FROM imports WHERE project_id = ? "
            "ORDER BY path, line, id",
            (project_id,),
        )
        for r in rows:
            grouped.setdefault(r["path"], []).append(
                ImportRef(module=r["module"], name=r["name"], alias=r["alias"], line=r["line"])
            )
        return grouped

    def references_by_path(self, project_id: str) -> dict[str, list[CodeReference]]:
        grouped: dict[str, list[CodeReference]] = {}
        rows = self._conn.execute(
            "SELECT path, kind, source, target, line FROM code_references WHERE project_id = ? "
            "ORDER BY path, line, id",
            (project_id,),
        )
        for r in rows:
            grouped.setdefault(r["path"], []).append(
                CodeReference(ReferenceKind(r["kind"]), r["source"], r["target"], r["line"])
            )
        return grouped

    def find_symbol(
        self, project_id: str, path: str, qualified_name: str, start_line: int
    ) -> CodeSymbol | None:
        row = self._conn.execute(
            "SELECT path, kind, name, qualified_name, parent, start_line, end_line, "
            "signature, doc, content_hash FROM symbols WHERE project_id = ? AND path = ? "
            "AND qualified_name = ? AND start_line = ?",
            (project_id, path, qualified_name, start_line),
        ).fetchone()
        return _row_to_symbol(row) if row else None

    def symbol_hashes(self, project_id: str, path: str, qualified_name: str) -> list[str]:
        """Content hashes of every symbol with this qualified name (duplicates are legal)."""
        rows = self._conn.execute(
            "SELECT content_hash FROM symbols WHERE project_id = ? AND path = ? "
            "AND qualified_name = ? AND content_hash IS NOT NULL ORDER BY start_line",
            (project_id, path, qualified_name),
        )
        return [r[0] for r in rows]

    def imports(self, project_id: str, path: str) -> list[ImportRef]:
        rows = self._conn.execute(
            "SELECT module, name, alias, line FROM imports "
            "WHERE project_id = ? AND path = ? ORDER BY line, id",
            (project_id, path),
        )
        return [
            ImportRef(module=r["module"], name=r["name"], alias=r["alias"], line=r["line"])
            for r in rows
        ]

    def counts(self, project_id: str) -> tuple[int, int]:
        """(symbols, imports) stored for the project."""
        symbols = self._conn.execute(
            "SELECT COUNT(*) FROM symbols WHERE project_id = ?", (project_id,)
        ).fetchone()[0]
        imports = self._conn.execute(
            "SELECT COUNT(*) FROM imports WHERE project_id = ?", (project_id,)
        ).fetchone()[0]
        return int(symbols), int(imports)

    def issue_counts(self, project_id: str) -> dict[str, int]:
        """Files whose structure is incomplete: partial, failed or stale."""
        row = self._conn.execute(
            """
            SELECT
                SUM(parse_status = 'partial') AS partial,
                SUM(parse_status = 'failed') AS failed,
                SUM(parse_status IS NOT NULL AND parsed_hash IS NOT content_hash) AS stale
            FROM files WHERE project_id = ?
            """,
            (project_id,),
        ).fetchone()
        return {k: int(row[k]) for k in ("partial", "failed", "stale") if row[k]}


def _row_to_symbol(r: sqlite3.Row) -> CodeSymbol:
    return CodeSymbol(
        kind=SymbolKind(r["kind"]),
        name=r["name"],
        qualified_name=r["qualified_name"],
        parent=r["parent"],
        start_line=r["start_line"],
        end_line=r["end_line"],
        signature=r["signature"],
        doc=r["doc"],
        content_hash=r["content_hash"],
    )


def _chunks(paths: Sequence[str] | None, size: int = 500) -> list[list[str] | None]:
    """SQLite caps bound parameters; split long path lists. None = no path filter."""
    if paths is None:
        return [None]
    items = list(paths)
    return [items[i : i + size] for i in range(0, len(items), size)]


def _row_to_state(row: sqlite3.Row) -> ParseState:
    status = row["parse_status"]
    return ParseState(
        language=row["language"],
        content_hash=row["content_hash"],
        status=ParseStatus(status) if status else None,
        parser_version=row["parser_version"],
        parsed_hash=row["parsed_hash"],
    )
