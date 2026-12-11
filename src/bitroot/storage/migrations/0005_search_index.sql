-- Full-text search over symbols, files and active memories (SQLite FTS5, BM25).
-- Text is pre-split by BitRoot (camelCase/snake_case/paths) before insertion, then
-- stemmed by the porter tokenizer, so "authentication" finds `authenticate_user`.
CREATE VIRTUAL TABLE search_index USING fts5(
    name,     -- the thing's own name: symbol name, file name, memory title
    context,  -- where it lives: path, parent symbol, kind, tags, anchors
    body,     -- what it says: signature, docstring, imports, memory text
    tokenize = 'porter unicode61 remove_diacritics 2'
);

-- Metadata for each search_index row (same rowid). A regular table so rows can be
-- found by project and path quickly; FTS5 cannot index non-text lookups.
CREATE TABLE search_docs (
    rowid       INTEGER PRIMARY KEY,
    project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('symbol', 'file', 'memory')),
    path        TEXT,           -- for symbol/file documents
    ref         TEXT NOT NULL   -- symbol: path::qualified_name@line, file: path, memory: id
) STRICT;

CREATE INDEX search_docs_by_path ON search_docs (project_id, path);
CREATE INDEX search_docs_by_ref ON search_docs (project_id, kind, ref);

-- Which version of the document builder produced a project's search rows. A
-- mismatch (including NULL for projects indexed before this migration) triggers a
-- full rebuild of that project's search documents.
ALTER TABLE projects ADD COLUMN search_version INTEGER;
