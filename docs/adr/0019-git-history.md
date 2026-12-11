# ADR 0019: Git history as engineering knowledge

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The blueprint lists *Git Change* ("commit and changed-file information") as a core
entity and Git as "one source of engineering knowledge". BitRoot used git only to
diff a change against the index (ADR 0009). It did not remember why a file changed,
or which files tend to change together.

## Decision

**Ingest commits at index time** (`services/git_history`, migration 0011):

- What is stored: commit id, commit time, subject (300 characters max) and the
  project-relative paths each non-merge commit touched (`git log --no-merges
  --no-renames --relative --name-only`). Author names and emails are *not* stored:
  they are personal data the use cases do not need.
- When: after every index run and on every continuous-indexing check, but `git log`
  runs only when `HEAD` differs from the last ingested head.
- Incremental: if the old head is an ancestor of the new one, only the new commits are
  read. Otherwise (rebase, reset, unrelated branch) the stored history is replaced.
- Bounded: the newest 5000 commits that touch the project are kept, and the state
  records when older history was cut off.
- Auxiliary: git errors are logged and never fail indexing. Projects outside git have
  no history and say so.
- Order: git's own log order is stored (`seq`), since commit times tie and can be
  out of order.

**Per-file history** (`bitroot log FILE`, `GET /v1/projects/{id}/files/history`, MCP
`get_file_history`): the file's recent commits and the files most often changed in the
same commits.

**In briefings and the UI.** Context packages gain "Recent changes (git)": the two
newest commits (date, id, subject) for each of the top three files in the package.
Bulk commits of more than 50 files are left out, since "format everything" says
nothing about one file. This adds no ranking; it shows facts about files the package
already chose. The UI's Code view shows a History panel (recent commits and co-changed
files) under the outline, and "Brief me" shows the recent changes.

**Co-change is a statistic, reported with its counts:**

- `together`: commits touching both files. `share`: `together` divided by the commits
  touching the target.
- Commits of more than 50 files (bulk formatting, licence headers, moves) are ignored.
- At least 2 shared commits are required.
- Every interface states that it is "a pattern in history, not a dependency".

## Measurement

Co-change was built from all but the newest 100 commits. Then, for each file in each
newer commit of 2 to 50 files, we checked whether its top 5 co-changed files included
another file of that commit. The baseline is the 5 most-changed files in the same
directory.

| Repository | Cases | Co-change gives a prediction | Hit rate when it does | Same-dir baseline on those cases | Same-dir overall | Co-change then same-dir |
| --- | --- | --- | --- | --- | --- | --- |
| Plane | 690 | 32% | 66% | 31% | 32% | 45% |
| BlueBottleCap | 541 | 24% | 53% | 61% | 39% | 37% |

portside (10 commits), study-desk (65) and BitRoot itself are too young to measure.

Ingesting Plane's history (5000 of 6707 non-merge commits) and re-indexing took 2.3 s.
No repository was written to.

## Consequences

- Co-change is useful on a large repository with feature-level directories (Plane),
  but not better than "same directory" on a repository organised by layer
  (BlueBottleCap). Because the result is mixed, co-change is **not** used to rank
  context packages or impact reports yet. It is shown as data with counts, for people
  and agents to weigh.
- Commit subjects are now stored. Later work could search them or suggest memories
  from commits; each needs its own measurement first. Showing them in briefings is
  presentation only and is not claimed to improve retrieval.
- History before the newest 5000 commits is not read; renames split a file's history
  in two (`--no-renames`).
