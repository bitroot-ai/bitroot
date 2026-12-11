"""Persistence for engineering memories, their anchors, tags and event log."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from bitroot.domain.memory import (
    Anchor,
    Confidence,
    Evidence,
    EvidenceKind,
    Memory,
    MemoryAction,
    MemoryEvent,
    MemoryKind,
    MemoryStatus,
    Provenance,
    SourceType,
)

_COLUMNS = (
    "id, project_id, kind, title, body, status, confidence, source_type, author, "
    "source_ref, created_at, updated_at, last_verified_at, superseded_by"
)


@dataclass(frozen=True, slots=True)
class MemoryFilter:
    statuses: Sequence[MemoryStatus] = (MemoryStatus.ACTIVE,)
    kinds: Sequence[MemoryKind] = ()
    tags: Sequence[str] = ()  # memory must carry every listed tag
    path: str | None = None  # anchored to this file, or to anything under this directory


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class MemoryRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # -- writes (callers wrap related writes in one transaction) ------------------

    def add(self, memory: Memory) -> None:
        p = memory.provenance
        self._conn.execute(
            f"INSERT INTO memories ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                memory.id, memory.project_id, memory.kind.value, memory.title, memory.body,
                memory.status.value, memory.confidence.value, p.source_type.value, p.author,
                p.source_ref, memory.created_at.isoformat(), memory.updated_at.isoformat(),
                memory.last_verified_at.isoformat() if memory.last_verified_at else None,
                memory.superseded_by,
            ),
        )  # fmt: skip
        self._conn.executemany(
            "INSERT INTO memory_tags (memory_id, tag) VALUES (?, ?)",
            ((memory.id, tag) for tag in memory.tags),
        )
        self.replace_anchors(memory.id, memory.anchors)
        self._conn.executemany(
            "INSERT INTO memory_evidence "
            "(memory_id, position, kind, ref, content_hash, noted_at) VALUES (?, ?, ?, ?, ?, ?)",
            (
                (memory.id, i, e.kind.value, e.ref, e.content_hash,
                 (e.noted_at or memory.created_at).isoformat())
                for i, e in enumerate(memory.evidence)
            ),
        )  # fmt: skip

    def replace_anchors(self, memory_id: str, anchors: Sequence[Anchor]) -> None:
        self._conn.execute("DELETE FROM memory_anchors WHERE memory_id = ?", (memory_id,))
        self._conn.executemany(
            "INSERT INTO memory_anchors (memory_id, path, symbol, file_hash, symbol_hash) "
            "VALUES (?, ?, ?, ?, ?)",
            ((memory_id, a.path, a.symbol or "", a.file_hash, a.symbol_hash) for a in anchors),
        )

    def set_status(
        self,
        memory_id: str,
        status: MemoryStatus,
        updated_at: datetime,
        superseded_by: str | None = None,
    ) -> None:
        self._conn.execute(
            "UPDATE memories SET status = ?, superseded_by = ?, updated_at = ? WHERE id = ?",
            (status.value, superseded_by, updated_at.isoformat(), memory_id),
        )

    def mark_verified(self, memory_id: str, at: datetime, confidence: Confidence) -> None:
        self._conn.execute(
            "UPDATE memories SET last_verified_at = ?, updated_at = ?, confidence = ? WHERE id = ?",
            (at.isoformat(), at.isoformat(), confidence.value, memory_id),
        )

    def add_event(self, event: MemoryEvent) -> None:
        self._conn.execute(
            "INSERT INTO memory_events (memory_id, action, actor, at, detail) "
            "VALUES (?, ?, ?, ?, ?)",
            (event.memory_id, event.action.value, event.actor, event.at.isoformat(), event.detail),
        )

    # -- reads ---------------------------------------------------------------------

    def resolve_id(self, project_id: str, id_or_prefix: str) -> list[str]:
        """Ids in the project matching a full id or a prefix (callers check uniqueness)."""
        escaped = id_or_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self._conn.execute(
            "SELECT id FROM memories WHERE project_id = ? AND id LIKE ? ESCAPE '\\' "
            "ORDER BY id LIMIT 10",
            (project_id, f"{escaped}%"),
        )
        return [r[0] for r in rows]

    def get(self, memory_id: str) -> Memory | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM memories WHERE id = ?", (memory_id,)
        ).fetchone()
        return self._hydrate([row])[0] if row else None

    def query(self, project_id: str, filters: MemoryFilter) -> list[Memory]:
        clauses = ["m.project_id = ?"]
        params: list[str | int] = [project_id]
        if filters.statuses:
            clauses.append(f"m.status IN ({', '.join('?' * len(filters.statuses))})")
            params.extend(s.value for s in filters.statuses)
        if filters.kinds:
            clauses.append(f"m.kind IN ({', '.join('?' * len(filters.kinds))})")
            params.extend(k.value for k in filters.kinds)
        for tag in filters.tags:
            clauses.append(
                "EXISTS (SELECT 1 FROM memory_tags t WHERE t.memory_id = m.id AND t.tag = ?)"
            )
            params.append(tag)
        if filters.path is not None:
            prefix = filters.path.rstrip("/")
            clauses.append(
                "EXISTS (SELECT 1 FROM memory_anchors a WHERE a.memory_id = m.id "
                "AND (a.path = ? OR substr(a.path, 1, ?) = ?))"
            )
            params.extend([prefix, len(prefix) + 1, f"{prefix}/"])
        sql = (
            f"SELECT {', '.join('m.' + c.strip() for c in _COLUMNS.split(','))} "
            f"FROM memories m WHERE {' AND '.join(clauses)} ORDER BY m.created_at DESC, m.id"
        )
        return self._hydrate(self._conn.execute(sql, params).fetchall())

    def events(self, memory_id: str) -> list[MemoryEvent]:
        rows = self._conn.execute(
            "SELECT memory_id, action, actor, at, detail FROM memory_events "
            "WHERE memory_id = ? ORDER BY id",
            (memory_id,),
        )
        return [
            MemoryEvent(
                memory_id=r["memory_id"],
                action=MemoryAction(r["action"]),
                actor=r["actor"],
                at=datetime.fromisoformat(r["at"]),
                detail=r["detail"],
            )
            for r in rows
        ]

    def counts(self, project_id: str) -> dict[str, int]:
        rows = self._conn.execute(
            "SELECT status, COUNT(*) FROM memories WHERE project_id = ? GROUP BY status",
            (project_id,),
        )
        return {r[0]: int(r[1]) for r in rows}

    def _hydrate(self, rows: Sequence[sqlite3.Row]) -> list[Memory]:
        if not rows:
            return []
        ids = [r["id"] for r in rows]
        marks = ", ".join("?" * len(ids))
        tags: dict[str, list[str]] = {i: [] for i in ids}
        for t in self._conn.execute(
            f"SELECT memory_id, tag FROM memory_tags WHERE memory_id IN ({marks}) ORDER BY tag",
            ids,
        ):
            tags[t[0]].append(t[1])
        anchors: dict[str, list[Anchor]] = {i: [] for i in ids}
        for a in self._conn.execute(
            "SELECT memory_id, path, symbol, file_hash, symbol_hash FROM memory_anchors "
            f"WHERE memory_id IN ({marks}) ORDER BY path, symbol",
            ids,
        ):
            anchors[a["memory_id"]].append(
                Anchor(
                    path=a["path"],
                    symbol=a["symbol"] or None,
                    file_hash=a["file_hash"],
                    symbol_hash=a["symbol_hash"],
                )
            )
        evidence: dict[str, list[Evidence]] = {i: [] for i in ids}
        for e in self._conn.execute(
            "SELECT memory_id, kind, ref, content_hash, noted_at FROM memory_evidence "
            f"WHERE memory_id IN ({marks}) ORDER BY memory_id, position",
            ids,
        ):
            evidence[e["memory_id"]].append(
                Evidence(
                    EvidenceKind(e["kind"]),
                    e["ref"],
                    e["content_hash"],
                    datetime.fromisoformat(e["noted_at"]),
                )
            )
        return [
            Memory(
                id=r["id"],
                project_id=r["project_id"],
                kind=MemoryKind(r["kind"]),
                title=r["title"],
                body=r["body"],
                status=MemoryStatus(r["status"]),
                confidence=Confidence(r["confidence"]),
                provenance=Provenance(
                    source_type=SourceType(r["source_type"]),
                    author=r["author"],
                    source_ref=r["source_ref"],
                ),
                created_at=datetime.fromisoformat(r["created_at"]),
                updated_at=datetime.fromisoformat(r["updated_at"]),
                last_verified_at=_dt(r["last_verified_at"]),
                tags=tags[r["id"]],
                anchors=anchors[r["id"]],
                superseded_by=r["superseded_by"],
                evidence=evidence[r["id"]],
            )
            for r in rows
        ]
