# ADR 0058: Code search ignores generic task words

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The first briefing names up to 5 code locations to look at first. In the recorded
10-rule Claude Code runs, agents seldom used them:

- they read 16% of the files the briefing named;
- the briefing named 12% of the files the agents went on to edit.

The audit's section 11 (`docs/TOKEN_EFFICIENCY_AUDIT.md`) replayed the briefings
offline (`scripts/pointer_eval/`).

- **A score threshold does not help.** The scores are flat, so cutting low-scoring
  pointers loses as many right ones as wrong ones.
- **The cause is the query.** Code search received the prompt as written, so generic
  words ("task", "code", "change", "summary", "let", …) matched unrelated code. Rule
  matching already drops these words (`memory_query`, ADR 0036).

## Decision

`SearchService.context` searches code and files with `code_query(task)`: the task's
file paths, then its words without `_TASK_WORDS` and stopwords. It falls back to the
task as written if nothing is left. Searches that are not briefings (`bitroot search`
and the `search_code` tool) are unchanged: their query is already a search, not a task.

## Consequences

The replay used the real implementation, scored against the files agents edited in
the recorded runs:

| Task set (runs) | Precision before → after | Recall before → after | Pointers per briefing |
|---|---|---|---|
| Second evaluation (144) | 11.1% → 29.0% | 16.7% → 28.0% | 4.2 → 3.4 |
| First evaluation (240) | 7.5% → 14.2% | 9.1% → 10.8% | 4.1 → 3.9 |

Rule selection is unchanged within noise on the 7 held-out rule sets, at both sizes (14
runs, `scripts/recall_eval.py`):

| | Before | After |
|---|---|---|
| Target rule in the briefing | 102 / 112 | 102 / 112 |
| Applicable rules shown | 432 | 434 |
| False positives | 751 | 738 |

Limits:

- Pointers remain weak: even filtered, most of them miss the files agents edit. Better
  retrieval is opportunity #3 of the audit.
- The 32 tasks have now been looked at, so later pointer work needs other tasks.
- Whether agents use fewer tokens or explore less is not measured. This ships after
  0.1.0b9 (whose wheel is pinned by the running evaluation) and is checked in the next
  token evaluation.
