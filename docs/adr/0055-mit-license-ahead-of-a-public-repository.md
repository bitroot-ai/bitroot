# ADR 0055: MIT license, ahead of making the repository public

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

BitRoot asks developers to run an install script and let a tool read their code, and
its claims rest on published benchmarks. Both are easier to trust when the source can
be read. The owner decided to make `bitroot-ai/bitroot` public, and chose MIT.

Before that, the whole history was checked:
- all 176 commits and every file version in them;
- the five benchmark transcript archives, unpacked (733 files).

No credentials were found. The only key-shaped string is AWS's documentation example,
`AKIAIOSFODNN7EXAMPLE`, in one test repository's code. Commit metadata uses the
owner's GitHub noreply address. Transcripts and benchmark logs contain local paths
under `~`; they are left in place, because rewriting the history would
alter published evidence.

## Decision

1. **License: MIT.** `LICENSE` at the root. `pyproject.toml` declares `license = "MIT"`
   with `license-files`, so the wheel carries `License-Expression: MIT` and the file.
2. **The owner makes the repository public**, in GitHub's settings. It is not done
   from here.
3. **Only after it is public**, the site, the README of `bitroot-feedback` and the
   status documents stop saying the source is private, and the site may link to it.
   Saying so earlier would be false.

## Consequences

- Anyone may use, change and sell BitRoot, including competitors. In exchange,
  developers can read what they install and check the benchmarks.
- The next release (0.1.0b7) is the first wheel with the MIT metadata; 0.1.0b6 says
  "Proprietary".
- The outreach drafts and the interview tracker named the projects and people to be
  contacted. They were moved out of the repository, to
  `~/Documents/BitRoot-private/beta-interviews/`. They remain in the history of commit
  `5c370c6`. The owner chose not to rewrite history: that would change the 82 commit
  hashes after it, including `27d451e`, which shows the second evaluation's plan was
  frozen before any run, and 23 documents cite such hashes. The drafts quote only
  public rules files, were never sent and name no individuals.
