-- Typed evidence for memories (ADR 0062): why a memory is believed. A memory may cite
-- commits, files, tests, decision records, sessions, issues and links. Path evidence
-- keeps the file's content hash when it was noted. `memories.source_ref` stays as it
-- was, for memories recorded before this table existed.
CREATE TABLE memory_evidence (
    memory_id     TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN
                    ('commit', 'file', 'test', 'adr', 'session', 'issue', 'url')),
    ref           TEXT NOT NULL CHECK (length(ref) > 0),
    content_hash  TEXT,
    noted_at      TEXT NOT NULL,
    PRIMARY KEY (memory_id, position)
) STRICT, WITHOUT ROWID;

-- A suggestion keeps its evidence as [{"kind": ..., "ref": ...}, ...]; it is checked
-- again, and hashed, when a person approves the suggestion.
ALTER TABLE memory_suggestions ADD COLUMN evidence_json TEXT NOT NULL DEFAULT '[]';
