-- References exactly as written in the code (calls, bases, JSX renders, attribute
-- types), one row per (kind, source, target) per file. Syntactic facts; removed with
-- their file.
CREATE TABLE code_references (
    id          INTEGER PRIMARY KEY,
    project_id  TEXT NOT NULL,
    path        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('call', 'inherit', 'render', 'attribute')),
    source      TEXT,           -- enclosing symbol (attribute: Class.attr); NULL = module
    target      TEXT NOT NULL,  -- dotted name as written
    line        INTEGER NOT NULL,
    FOREIGN KEY (project_id, path) REFERENCES files (project_id, path) ON DELETE CASCADE
) STRICT;

CREATE INDEX code_references_by_file ON code_references (project_id, path);

-- Relationships derived from imports, references and symbols. Every row says how it
-- was established (`method`) and how sure BitRoot is (`resolution`):
--   resolved   — followed deterministically (relative path, import binding, same file)
--   inferred   — chosen by a heuristic (naming convention, unique name, nearest match)
--   external   — an import of something outside the project (target_path NULL)
--   unresolved — a project-local import whose target could not be found
-- Derived data: rebuilt from the stored facts whenever the index changes.
CREATE TABLE relationships (
    id             INTEGER PRIMARY KEY,
    project_id     TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind           TEXT NOT NULL
                   CHECK (kind IN ('imports', 'calls', 'inherits', 'renders', 'tests')),
    source_path    TEXT NOT NULL,
    source_symbol  TEXT,        -- NULL = the file itself (module level)
    target_path    TEXT,        -- NULL for external/unresolved imports
    target_symbol  TEXT,        -- NULL = the whole file/module
    target_name    TEXT NOT NULL,  -- what the code wrote: import specifier or callee
    resolution     TEXT NOT NULL
                   CHECK (resolution IN ('resolved', 'inferred', 'external', 'unresolved')),
    method         TEXT NOT NULL,
    line           INTEGER
) STRICT;

CREATE INDEX relationships_by_source ON relationships (project_id, source_path);
CREATE INDEX relationships_by_target ON relationships (project_id, target_path);

-- Which resolver version produced a project's relationships (NULL = never built).
ALTER TABLE projects ADD COLUMN relationship_version INTEGER;
