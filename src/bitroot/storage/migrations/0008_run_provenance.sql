-- Provenance of each index run:
--   revision   the git commit checked out when the run scanned (NULL outside git or
--              in a repository without commits); the working tree may differ from it
--   owner_pid  the process that ran it, so a run left 'running' by a process that
--              died can be recognised and marked as interrupted
ALTER TABLE index_runs ADD COLUMN revision TEXT;
ALTER TABLE index_runs ADD COLUMN owner_pid INTEGER;
