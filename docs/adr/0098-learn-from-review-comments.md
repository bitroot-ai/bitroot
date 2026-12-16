# ADR 0098: Learn from code-review comments

Date: 2026-12-16 · Status: accepted

## Context
Self-learning (capture) is the priority gap. Observed knowledge (ADR 0063) reads build
files and fix commits. What reviewers repeat in pull requests ("use the money helper",
"don't import the database from views") is team knowledge that rarely reaches a rules
file, and it is the closest thing to written team rules most projects have.

## Decision
`bitroot memory observe --reviews` reads inline review comments on the 30 most recent
merged pull requests with the GitHub CLI and suggests the ones that read like guidance:
- kept: comments with rule words (always, never, don't, avoid, prefer, should, must,
  instead of, make sure…), 25–600 characters, on a file BitRoot has indexed;
- dropped: bots, "nit"/"lgtm"/"thanks" replies, suggested-change blocks, questions;
- each becomes a pending `convention` suggestion by "bitroot", anchored to the file,
  with the comment's URL as evidence and the reviewer and PR named in the body.

As with every observed suggestion, a person approves each one; nothing is trusted
automatically. It is opt-in because it needs `gh` signed in and the network; BitRoot
otherwise sends nothing.

## Consequences
- Not measured yet: how many comments pass the filter on real repositories, and how
  many a person approves. Until then this is unproven.
- Only GitHub. GitLab and others would need their own fetcher; the parser and
  filter are shared.
