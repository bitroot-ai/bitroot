-- Per-symbol source hash, so memories anchored to a symbol go stale only when that
-- symbol changes. Filled when files are re-parsed (extractor VERSION 2).
ALTER TABLE symbols ADD COLUMN content_hash TEXT;

CREATE INDEX symbols_by_qualified_name ON symbols (project_id, path, qualified_name);

-- Engineering memories. Never hard-deleted: status moves to superseded/retracted.
CREATE TABLE memories (
    id                TEXT PRIMARY KEY,
    project_id        TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind              TEXT NOT NULL CHECK (kind IN
                        ('decision', 'constraint', 'convention', 'bug', 'fix',
                         'instruction', 'note')),
    title             TEXT NOT NULL CHECK (length(trim(title)) > 0),
    body              TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('active', 'superseded', 'retracted')),
    confidence        TEXT NOT NULL CHECK (confidence IN ('verified', 'asserted', 'inferred')),
    source_type       TEXT NOT NULL CHECK (source_type IN ('human', 'agent', 'system')),
    author            TEXT NOT NULL,
    source_ref        TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    last_verified_at  TEXT,
    superseded_by     TEXT REFERENCES memories(id)
) STRICT;

CREATE INDEX memories_by_project ON memories (project_id, status, kind);

CREATE TABLE memory_tags (
    memory_id  TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    tag        TEXT NOT NULL,
    PRIMARY KEY (memory_id, tag)
) STRICT, WITHOUT ROWID;

CREATE INDEX memory_tags_by_tag ON memory_tags (tag);

-- What code a memory is about. Deliberately NOT a foreign key to files: when the
-- file disappears the memory must survive and be flagged, not cascade away.
CREATE TABLE memory_anchors (
    memory_id    TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    path         TEXT NOT NULL,
    symbol       TEXT NOT NULL DEFAULT '',  -- '' = whole file (keeps the PK simple)
    file_hash    TEXT NOT NULL,
    symbol_hash  TEXT,
    PRIMARY KEY (memory_id, path, symbol)
) STRICT, WITHOUT ROWID;

CREATE INDEX memory_anchors_by_path ON memory_anchors (path);

-- Append-only audit trail.
CREATE TABLE memory_events (
    id         INTEGER PRIMARY KEY,
    memory_id  TEXT NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    action     TEXT NOT NULL CHECK (action IN ('created', 'verified', 'superseded', 'retracted')),
    actor      TEXT NOT NULL,
    at         TEXT NOT NULL,
    detail     TEXT
) STRICT;

CREATE INDEX memory_events_by_memory ON memory_events (memory_id, id);
