-- Git history read from the repository (ADR 0019): commit id, time, subject and the
-- project-relative paths each commit touched. No author names or emails.
CREATE TABLE git_commits (
    project_id    TEXT NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
    sha           TEXT NOT NULL,
    committed_at  TEXT NOT NULL,
    subject       TEXT NOT NULL,
    file_count    INTEGER NOT NULL,
    seq           INTEGER NOT NULL,  -- git log order: higher is newer
    PRIMARY KEY (project_id, sha)
) STRICT;

CREATE INDEX git_commits_by_seq ON git_commits (project_id, seq);

CREATE TABLE git_commit_files (
    project_id  TEXT NOT NULL,
    sha         TEXT NOT NULL,
    path        TEXT NOT NULL,
    PRIMARY KEY (project_id, sha, path),
    FOREIGN KEY (project_id, sha) REFERENCES git_commits (project_id, sha) ON DELETE CASCADE
) STRICT;

CREATE INDEX git_commit_files_by_path ON git_commit_files (project_id, path);

CREATE TABLE git_history_state (
    project_id  TEXT PRIMARY KEY REFERENCES projects (id) ON DELETE CASCADE,
    head        TEXT,
    truncated   INTEGER NOT NULL DEFAULT 0,
    synced_at   TEXT NOT NULL
) STRICT;
