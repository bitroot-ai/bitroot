-- Who asked BitRoot for context, what they asked, what they got, and whether it
-- helped. Kept locally only, for provenance and for measuring context quality from
-- real use. Recording can be turned off with BITROOT_HISTORY=off.

-- One connection of an agent or tool: an MCP server process serving one client, or an
-- API/CLI caller. Not tied to one project: an agent may query several.
CREATE TABLE agent_sessions (
    id              TEXT PRIMARY KEY,
    interface       TEXT NOT NULL CHECK (interface IN ('mcp', 'api', 'cli')),
    client_name     TEXT,            -- as the client reported it (MCP clientInfo), if any
    client_version  TEXT,
    writes_allowed  INTEGER NOT NULL DEFAULT 0,
    started_at      TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    ended_at        TEXT,
    tool_calls      INTEGER NOT NULL DEFAULT 0
) STRICT;

-- Every context package produced: the task, the index it was answered from, the items
-- returned (as references, not content) and an optional rating.
CREATE TABLE context_queries (
    id             TEXT PRIMARY KEY,
    project_id     TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    session_id     TEXT REFERENCES agent_sessions(id) ON DELETE SET NULL,
    interface      TEXT NOT NULL CHECK (interface IN ('mcp', 'api', 'cli')),
    task           TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    duration_ms    INTEGER NOT NULL,
    index_run_id   TEXT,            -- the last successful index run it was answered from
    items_json     TEXT NOT NULL,   -- {"code": [refs], "files": [...], "memories": [ids], "related": [...]}
    warnings       INTEGER NOT NULL DEFAULT 0,
    rating         TEXT CHECK (rating IN ('useful', 'partly', 'not_useful')),
    rating_note    TEXT,
    rated_by       TEXT,
    rated_at       TEXT
) STRICT;

CREATE INDEX context_queries_by_project ON context_queries (project_id, created_at);
CREATE INDEX context_queries_by_session ON context_queries (session_id);
