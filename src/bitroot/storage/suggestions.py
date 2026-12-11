"""Persistence for agent-suggested memories and the per-project recording policy."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import datetime

from bitroot.domain.memory import (
    ALL_KINDS,
    Evidence,
    EvidenceKind,
    MemoryKind,
    MemoryPolicy,
    MemorySuggestion,
    Provenance,
    RecordingMode,
    SourceType,
    SuggestedAnchor,
    SuggestionStatus,
)

_COLUMNS = (
    "id, project_id, kind, title, body, tags_json, anchors_json, source_type, author, "
    "source_ref, supersedes, status, suggested_at, decided_at, decided_by, decision_note, "
    "memory_id, evidence_json"
)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class SuggestionRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # -- suggestions ---------------------------------------------------------------

    def add(self, s: MemorySuggestion) -> None:
        p = s.provenance
        self._conn.execute(
            f"INSERT INTO memory_suggestions ({_COLUMNS}) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                s.id, s.project_id, s.kind.value, s.title, s.body, json.dumps(s.tags),
                json.dumps([{"path": a.path, "symbol": a.symbol} for a in s.anchors]),
                p.source_type.value, p.author, p.source_ref, s.supersedes, s.status.value,
                s.suggested_at.isoformat(), None, None, None, None,
                json.dumps([{"kind": e.kind.value, "ref": e.ref} for e in s.evidence]),
            ),
        )  # fmt: skip

    def decide(
        self,
        suggestion_id: str,
        status: SuggestionStatus,
        at: datetime,
        by: str,
        note: str | None,
        memory_id: str | None = None,
    ) -> bool:
        """Decide a pending suggestion; False if it was no longer pending."""
        cursor = self._conn.execute(
            "UPDATE memory_suggestions SET status = ?, decided_at = ?, decided_by = ?, "
            "decision_note = ?, memory_id = ? WHERE id = ? AND status = 'pending'",
            (status.value, at.isoformat(), by, note, memory_id, suggestion_id),
        )
        return cursor.rowcount == 1

    def get(self, suggestion_id: str) -> MemorySuggestion | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM memory_suggestions WHERE id = ?", (suggestion_id,)
        ).fetchone()
        return self._hydrate(row) if row else None

    def resolve_id(self, project_id: str, id_or_prefix: str) -> list[str]:
        escaped = id_or_prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self._conn.execute(
            "SELECT id FROM memory_suggestions WHERE project_id = ? AND id LIKE ? ESCAPE '\\' "
            "ORDER BY id LIMIT 10",
            (project_id, f"{escaped}%"),
        )
        return [r[0] for r in rows]

    def query(
        self, project_id: str, statuses: Sequence[SuggestionStatus] = (SuggestionStatus.PENDING,)
    ) -> list[MemorySuggestion]:
        """Oldest first, so a review queue is worked in the order things were suggested."""
        sql = f"SELECT {_COLUMNS} FROM memory_suggestions WHERE project_id = ?"
        params: list[str] = [project_id]
        if statuses:
            sql += f" AND status IN ({', '.join('?' * len(statuses))})"
            params.extend(s.value for s in statuses)
        rows = self._conn.execute(sql + " ORDER BY suggested_at, id", params).fetchall()
        return [self._hydrate(r) for r in rows]

    def count_pending(self, project_id: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM memory_suggestions WHERE project_id = ? AND status = 'pending'",
            (project_id,),
        ).fetchone()
        return int(row[0])

    @staticmethod
    def _hydrate(r: sqlite3.Row) -> MemorySuggestion:
        return MemorySuggestion(
            id=r["id"],
            project_id=r["project_id"],
            kind=MemoryKind(r["kind"]),
            title=r["title"],
            body=r["body"],
            provenance=Provenance(SourceType(r["source_type"]), r["author"], r["source_ref"]),
            status=SuggestionStatus(r["status"]),
            suggested_at=datetime.fromisoformat(r["suggested_at"]),
            tags=list(json.loads(r["tags_json"])),
            anchors=[
                SuggestedAnchor(a["path"], a.get("symbol")) for a in json.loads(r["anchors_json"])
            ],
            supersedes=r["supersedes"],
            decided_at=_dt(r["decided_at"]),
            decided_by=r["decided_by"],
            decision_note=r["decision_note"],
            memory_id=r["memory_id"],
            evidence=[
                Evidence(EvidenceKind(e["kind"]), e["ref"]) for e in json.loads(r["evidence_json"])
            ],
        )

    # -- policy --------------------------------------------------------------------

    def policy(self, project_id: str) -> MemoryPolicy:
        rows = self._conn.execute(
            "SELECT kind, mode FROM memory_policies WHERE project_id = ?", (project_id,)
        ).fetchall()
        default = RecordingMode.REVIEW
        kinds: dict[MemoryKind, RecordingMode] = {}
        for row in rows:
            if row["kind"] == ALL_KINDS:
                default = RecordingMode(row["mode"])
            else:
                kinds[MemoryKind(row["kind"])] = RecordingMode(row["mode"])
        return MemoryPolicy(default, kinds)

    def set_policy(
        self, project_id: str, kind: str, mode: RecordingMode, by: str, at: datetime
    ) -> None:
        self._conn.execute(
            "INSERT INTO memory_policies (project_id, kind, mode, set_by, set_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (project_id, kind) DO UPDATE SET "
            "mode = excluded.mode, set_by = excluded.set_by, set_at = excluded.set_at",
            (project_id, kind, mode.value, by, at.isoformat()),
        )
