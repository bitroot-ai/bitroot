-- The words a file uses (identifiers, comments, strings), so search can find code by
-- what its body says, not only by its declared names. Derived from the file's bytes
-- at `content_hash`; recomputed when the content changes; removed with the file.
CREATE TABLE file_words (
    project_id    TEXT NOT NULL,
    path          TEXT NOT NULL,
    content_hash  TEXT NOT NULL,   -- the file content these words were read from
    words         TEXT NOT NULL,   -- distinct terms, space-separated, first-seen order
    PRIMARY KEY (project_id, path),
    FOREIGN KEY (project_id, path) REFERENCES files (project_id, path) ON DELETE CASCADE
) STRICT, WITHOUT ROWID;

-- FTS5 tables cannot gain columns, so recreate the search index with a fourth,
-- low-weight column for those words. Its documents are derived data: dropping them
-- and clearing search_version makes every project rebuild them on next use.
DROP TABLE search_index;
CREATE VIRTUAL TABLE search_index USING fts5(
    name,     -- the thing's own name: symbol name, file name, memory title
    context,  -- where it lives: path, parent symbol, kind, tags, anchors
    body,     -- what it says: signature, docstring, imports, memory text
    words,    -- files only: every word the file's content uses
    tokenize = 'porter unicode61 remove_diacritics 2'
);
DELETE FROM search_docs;
UPDATE projects SET search_version = NULL;
