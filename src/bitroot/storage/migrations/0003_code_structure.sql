-- Parse state per file. NULL parse_status means the language has no parser.
-- parsed_hash records which content the stored symbols/imports describe, so
-- parsed_hash != content_hash marks structure as stale.
ALTER TABLE files ADD COLUMN parse_status TEXT
    CHECK (parse_status IN ('parsed', 'partial', 'failed'));
ALTER TABLE files ADD COLUMN parser_version INTEGER;
ALTER TABLE files ADD COLUMN parsed_hash TEXT;
ALTER TABLE files ADD COLUMN parse_error TEXT;

ALTER TABLE index_runs ADD COLUMN files_parsed INTEGER;
ALTER TABLE index_runs ADD COLUMN files_partial INTEGER;
ALTER TABLE index_runs ADD COLUMN files_parse_failed INTEGER;

-- Declarations extracted by Tree-sitter. Removed automatically with their file.
CREATE TABLE symbols (
    id              INTEGER PRIMARY KEY,
    project_id      TEXT NOT NULL,
    path            TEXT NOT NULL,
    kind            TEXT NOT NULL,
    name            TEXT NOT NULL,
    qualified_name  TEXT NOT NULL,
    parent          TEXT,
    start_line      INTEGER NOT NULL,
    end_line        INTEGER NOT NULL,
    signature       TEXT NOT NULL,
    doc             TEXT,
    FOREIGN KEY (project_id, path) REFERENCES files (project_id, path) ON DELETE CASCADE
) STRICT;

CREATE INDEX symbols_by_file ON symbols (project_id, path);
CREATE INDEX symbols_by_name ON symbols (project_id, name);

-- Import statements as written (unresolved).
CREATE TABLE imports (
    id          INTEGER PRIMARY KEY,
    project_id  TEXT NOT NULL,
    path        TEXT NOT NULL,
    module      TEXT NOT NULL,
    name        TEXT,
    alias       TEXT,
    line        INTEGER NOT NULL,
    FOREIGN KEY (project_id, path) REFERENCES files (project_id, path) ON DELETE CASCADE
) STRICT;

CREATE INDEX imports_by_file ON imports (project_id, path);
CREATE INDEX imports_by_module ON imports (project_id, module);
