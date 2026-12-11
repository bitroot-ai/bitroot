"""Persistence for the full-text search index."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from bitroot.domain.search import ResultKind


@dataclass(frozen=True, slots=True)
class SearchDocument:
    kind: ResultKind
    ref: str
    path: str | None
    name: str
    context: str
    body: str
    words: str = ""  # files only: the words the file's content uses


@dataclass(frozen=True, slots=True)
class SearchRow:
    kind: ResultKind
    ref: str
    path: str | None
    bm25: float  # FTS5 bm25(): lower (more negative) is more relevant
    matched: list[str]  # words the query matched, from highlight()
    bm25_text: float = 0.0  # bm25() over name, context and body only (no file words)


_HIGHLIGHT_OPEN, _HIGHLIGHT_CLOSE = "\x02", "\x03"


class SearchRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # -- maintenance (call inside a transaction) ---------------------------------

    def add(self, project_id: str, documents: Iterable[SearchDocument]) -> None:
        for doc in documents:
            cursor = self._conn.execute(
                "INSERT INTO search_docs (project_id, kind, path, ref) VALUES (?, ?, ?, ?)",
                (project_id, doc.kind.value, doc.path, doc.ref),
            )
            self._conn.execute(
                "INSERT INTO search_index (rowid, name, context, body, words) "
                "VALUES (?, ?, ?, ?, ?)",
                (cursor.lastrowid, doc.name, doc.context, doc.body, doc.words),
            )

    def delete_paths(self, project_id: str, paths: Sequence[str]) -> None:
        """Remove symbol and file documents for these paths."""
        for path in paths:
            self._delete_where("project_id = ? AND path = ?", (project_id, path))

    def delete_memory(self, project_id: str, memory_id: str) -> None:
        self._delete_where(
            "project_id = ? AND kind = 'memory' AND ref = ?", (project_id, memory_id)
        )

    def delete_project(self, project_id: str) -> None:
        self._delete_where("project_id = ?", (project_id,))

    def _delete_where(self, where: str, params: tuple[str, ...]) -> None:
        rowids = [
            r[0] for r in self._conn.execute(f"SELECT rowid FROM search_docs WHERE {where}", params)
        ]
        for start in range(0, len(rowids), 500):
            chunk = rowids[start : start + 500]
            marks = ", ".join("?" * len(chunk))
            self._conn.execute(f"DELETE FROM search_index WHERE rowid IN ({marks})", chunk)
            self._conn.execute(f"DELETE FROM search_docs WHERE rowid IN ({marks})", chunk)

    def orphans(self) -> int:
        """Search-index rows with no metadata row (left by an interrupted or external
        change). They belong to no project and would collide with new rows."""
        row = self._conn.execute(
            "SELECT COUNT(*) FROM search_index WHERE rowid NOT IN (SELECT rowid FROM search_docs)"
        ).fetchone()
        return int(row[0])

    def delete_orphans(self) -> None:
        self._conn.execute(
            "DELETE FROM search_index WHERE rowid NOT IN (SELECT rowid FROM search_docs)"
        )

    def version(self, project_id: str) -> int | None:
        row = self._conn.execute(
            "SELECT search_version FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        return row[0] if row else None

    def set_version(self, project_id: str, version: int) -> None:
        self._conn.execute(
            "UPDATE projects SET search_version = ? WHERE id = ?", (version, project_id)
        )

    # -- queries -----------------------------------------------------------------

    def search(
        self,
        project_id: str,
        match: str,
        kinds: Sequence[ResultKind],
        limit: int,
        weights: tuple[float, float, float, float],
    ) -> list[SearchRow]:
        kind_marks = ", ".join("?" * len(kinds))
        w_name, w_context, w_body, w_words = weights
        rows = self._conn.execute(
            f"""
            SELECT d.kind, d.ref, d.path,
                   bm25(search_index, ?, ?, ?, ?) AS rank,
                   bm25(search_index, ?, ?, ?, 0.0) AS rank_text,
                   highlight(search_index, 0, ?, ?) AS h0,
                   highlight(search_index, 1, ?, ?) AS h1,
                   highlight(search_index, 2, ?, ?) AS h2,
                   highlight(search_index, 3, ?, ?) AS h3
            FROM search_index
            JOIN search_docs d ON d.rowid = search_index.rowid
            WHERE search_index MATCH ? AND d.project_id = ? AND d.kind IN ({kind_marks})
            ORDER BY rank
            LIMIT ?
            """,
            (
                w_name, w_context, w_body, w_words,
                w_name, w_context, w_body,
                _HIGHLIGHT_OPEN, _HIGHLIGHT_CLOSE,
                _HIGHLIGHT_OPEN, _HIGHLIGHT_CLOSE,
                _HIGHLIGHT_OPEN, _HIGHLIGHT_CLOSE,
                _HIGHLIGHT_OPEN, _HIGHLIGHT_CLOSE,
                match, project_id, *[k.value for k in kinds], limit,
            ),
        )  # fmt: skip
        return [
            SearchRow(
                kind=ResultKind(r["kind"]),
                ref=r["ref"],
                path=r["path"],
                bm25=float(r["rank"]),
                matched=_highlighted(r["h0"], r["h1"], r["h2"], r["h3"]),
                bm25_text=float(r["rank_text"]),
            )
            for r in rows
        ]

    def file_word_matches(
        self, project_id: str, terms: Sequence[str]
    ) -> tuple[int, dict[str, set[str]]]:
        """Number of file documents in the project, and for each term the files whose
        words column uses it (prefix-matched and stemmed like the search itself)."""
        total = self._conn.execute(
            "SELECT COUNT(*) FROM search_docs WHERE project_id = ? AND kind = 'file'",
            (project_id,),
        ).fetchone()[0]
        found: dict[str, set[str]] = {}
        for term in terms:
            pattern = f'"{term}"*' if len(term) >= 3 else f'"{term}"'
            found[term] = {
                r[0]
                for r in self._conn.execute(
                    "SELECT d.ref FROM search_index JOIN search_docs d "
                    "ON d.rowid = search_index.rowid "
                    "WHERE search_index MATCH ? AND d.project_id = ? AND d.kind = 'file'",
                    (f"words : {pattern}", project_id),
                )
            }
        return int(total), found


def _highlighted(*columns: str | None) -> list[str]:
    words: list[str] = []
    for text in columns:
        if not text:
            continue
        rest = text
        while _HIGHLIGHT_OPEN in rest:
            _, _, after = rest.partition(_HIGHLIGHT_OPEN)
            word, _, rest = after.partition(_HIGHLIGHT_CLOSE)
            word = word.lower()
            if word and word not in words:
                words.append(word)
    return words
