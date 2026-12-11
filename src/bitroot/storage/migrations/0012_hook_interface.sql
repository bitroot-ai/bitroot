-- Briefings added by an agent hook (ADR 0030) are recorded as interface 'hook'.
-- SQLite cannot change a CHECK constraint in place, so context_queries is rebuilt.
-- No table references context_queries, so dropping the old copy cascades nowhere.

CREATE TABLE context_queries_new (
    id             TEXT PRIMARY KEY,
    project_id     TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    session_id     TEXT REFERENCES agent_sessions(id) ON DELETE SET NULL,
    interface      TEXT NOT NULL CHECK (interface IN ('mcp', 'api', 'cli', 'hook')),
    task           TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    duration_ms    INTEGER NOT NULL,
    index_run_id   TEXT,
    items_json     TEXT NOT NULL,
    warnings       INTEGER NOT NULL DEFAULT 0,
    rating         TEXT CHECK (rating IN ('useful', 'partly', 'not_useful')),
    rating_note    TEXT,
    rated_by       TEXT,
    rated_at       TEXT
) STRICT;

INSERT INTO context_queries_new SELECT * FROM context_queries;
DROP TABLE context_queries;
ALTER TABLE context_queries_new RENAME TO context_queries;

CREATE INDEX context_queries_by_project ON context_queries (project_id, created_at);
CREATE INDEX context_queries_by_session ON context_queries (session_id);
