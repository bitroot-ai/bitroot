-- Index runs: one row per `bitroot index` execution, kept for provenance.
CREATE TABLE index_runs (
    id               TEXT PRIMARY KEY,
    project_id       TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    status           TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at       TEXT NOT NULL,
    finished_at      TEXT,
    scanner_version  INTEGER NOT NULL,
    source           TEXT,               -- 'git' | 'filesystem'
    files_added      INTEGER,
    files_modified   INTEGER,
    files_deleted    INTEGER,
    files_unchanged  INTEGER,
    skipped_json     TEXT NOT NULL DEFAULT '{}',  -- {"binary": 3, ...}
    error            TEXT
) STRICT;

CREATE INDEX index_runs_by_project ON index_runs (project_id, started_at);

-- Current snapshot of each project's working tree, as of its last successful run.
CREATE TABLE files (
    project_id           TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path                 TEXT NOT NULL,   -- POSIX, relative to the project root
    language             TEXT,
    size_bytes           INTEGER NOT NULL,
    mtime_ns             INTEGER NOT NULL,
    content_hash         TEXT NOT NULL,   -- SHA-256 hex
    first_seen_run_id    TEXT NOT NULL REFERENCES index_runs(id),
    last_changed_run_id  TEXT NOT NULL REFERENCES index_runs(id),
    PRIMARY KEY (project_id, path)
) STRICT, WITHOUT ROWID;

CREATE INDEX files_by_language ON files (project_id, language);
