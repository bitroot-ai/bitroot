# 0087 Words in any script, and look-alike rules without anchors

Date: 2026-12-12
Status: accepted (fixes QA-6 and QA-7 of `docs/QA_2026-12.md`)

## Context

- **QA-6.** Every word splitter matched `[A-Za-z0-9]` only. `bitroot search привет`
  failed with "contains no searchable words", and a rule written in Russian, Hindi or
  Japanese could reach a briefing only through anchors. Memory titles and bodies were
  already in the full-text index (SQLite `unicode61`); the query side dropped the
  words. Chinese, Japanese and Korean have no spaces, so `常に型ヒントを使う` is a
  single token that no shorter query matches.
- **QA-7.** In a data folder that also holds a large project (word weights are shared
  across projects), the task "add a handler calling service42" against 300 imported
  rules "Never call serviceN directly from handlers" briefed Rules 42, 102 and 103.
  It also flagged 42/102 and 42/103 as possible contradictions. There were two causes:
  1. Rules that match the same words share their text score (ADR 0039), but only
     rules *with anchors* were grouped. Each rule's matched words also included its
     own `serviceN`, so no two rules ever matched "the same words".
  2. Title likeness ignored words under 3 characters (so `42` did not count), and
     every imported title starts with `CLAUDE.md:`. "Rule 42" and "Rule 102" were
     67% alike, above the 60% bar.

## Decision

1. Tokens are runs of letters and digits in any script, plus the combining marks of
   Indic, Thai, Hebrew and Arabic words. ASCII text splits exactly as before.
2. CJK runs also yield overlapping two-character pieces, on both sides: queries,
   file words, symbol and file documents, and memory documents (appended to the
   body). `SEARCH_VERSION` 2 → 3, so every project rebuilds its search documents on
   next use. File words are refreshed when a file's content changes.
3. Text-score sharing groups every rule not anchored to the task's code, and keys
   each group by the *task's* terms a rule matched (`task_terms_matched`). A
   highlighted word is named by the task term it stands for, exact matches first.
4. Title likeness drops a leading source file (`CLAUDE.md: `), counts numbers of
   any length, and counts words of 3+ letters in any script.

## Measured

The offline recall evaluation (`scripts/recall_eval.py`, no agents) ran before and
after on every held-out suite. Rows are in `docs/benchmarks/qa-2026-12/`.

- Rules added with anchors (the recorded mode), 9 suites × small/scale: target hits,
  applicable rules and false positives are **unchanged** in all 18 runs. One suite's
  median briefing is 8–16 characters shorter.
- Rules imported from CLAUDE.md (`--import bare|named`, scale), 5 suites:

  | suite | mode | target before → after | applicable | false positives |
  |---|---|---|---|---|
  | recall_holdout | bare | 7/8 → 7/8 | 16 → 15 /21 | 63/86 → 60/82 |
  | recall_holdout5 | bare | 7/8 → **8/8** | 27 → 28 /50 | 54/85 → 51/83 |
  | recall_holdout7 | bare | 6/8 → 6/8 | 36 → 38 /57 | 47/90 → 45/90 |
  | recall_holdout7 | named | 6/8 → 6/8 | 42 → 42 /57 | 34/80 → 33/79 |
  | others (3, 9; 1, 5 named) | | unchanged | unchanged | unchanged |

  Net: +1 target, +2 applicable rules (one lost on recall_holdout), 9 fewer false
  positives. Every suite is a dev set by now (see ADR 0039), and the same author wrote
  the sets and the change.
- QA-7's case now briefs Rule 42 alone, with no contradiction note.

## Consequences

- Non-English teams' rules match by their words. Thai and Lao text without spaces
  is still a single token per run.
- Upgrading rebuilds search documents once per project (seconds for most repos).
