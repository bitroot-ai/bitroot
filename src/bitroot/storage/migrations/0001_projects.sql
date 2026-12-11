-- Registered projects (software repositories).
-- Timestamps are ISO-8601 UTC strings; ids are opaque hex UUIDs.
CREATE TABLE projects (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    root_path   TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
) STRICT;
