-- Memories agents suggest wait here for a person (ADR 0034). They are not memories:
-- nothing reads this table for search, briefings or retrieval, so an agent's
-- assumption never becomes engineering knowledge until someone approves it.
-- Approving copies it into `memories` (keeping its provenance); suggestions are never
-- deleted, so the decision and who made it stay on record.
CREATE TABLE memory_suggestions (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CHECK (kind IN
                      ('decision', 'constraint', 'convention', 'bug', 'fix',
                       'instruction', 'note')),
    title           TEXT NOT NULL CHECK (length(trim(title)) > 0),
    body            TEXT NOT NULL,
    tags_json       TEXT NOT NULL,   -- ["tag", ...]
    anchors_json    TEXT NOT NULL,   -- [{"path": ..., "symbol": ...}, ...]; re-checked on approval
    source_type     TEXT NOT NULL CHECK (source_type IN ('agent', 'system')),
    author          TEXT NOT NULL,
    source_ref      TEXT,
    supersedes      TEXT REFERENCES memories(id),
    status          TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
    suggested_at    TEXT NOT NULL,
    decided_at      TEXT,
    decided_by      TEXT,
    decision_note   TEXT,
    memory_id       TEXT REFERENCES memories(id)  -- the memory an approval created
) STRICT;

CREATE INDEX memory_suggestions_by_project ON memory_suggestions (project_id, status);

-- How agent-suggested memories are handled, per project and memory kind. No row means
-- 'review' (a person approves each one); kind '*' is the project's default.
CREATE TABLE memory_policies (
    project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN
                  ('*', 'decision', 'constraint', 'convention', 'bug', 'fix',
                   'instruction', 'note')),
    mode        TEXT NOT NULL CHECK (mode IN ('review', 'record')),
    set_by      TEXT NOT NULL,
    set_at      TEXT NOT NULL,
    PRIMARY KEY (project_id, kind)
) STRICT, WITHOUT ROWID;
