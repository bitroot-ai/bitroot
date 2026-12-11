-- HTTP endpoints declared in code (ADR 0018). Facts from syntax, replaced with the
-- file's other parse results and removed with the file.
CREATE TABLE http_routes (
    id          INTEGER PRIMARY KEY,
    project_id  TEXT NOT NULL,
    path        TEXT NOT NULL,
    method      TEXT NOT NULL,
    route       TEXT NOT NULL,
    handler     TEXT,
    line        INTEGER NOT NULL,
    framework   TEXT NOT NULL,
    FOREIGN KEY (project_id, path) REFERENCES files (project_id, path) ON DELETE CASCADE
) STRICT;

CREATE INDEX http_routes_by_file ON http_routes (project_id, path);
CREATE INDEX http_routes_by_project ON http_routes (project_id, route);
