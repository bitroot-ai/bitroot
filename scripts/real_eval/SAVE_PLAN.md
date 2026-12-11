# Token-savings evaluation plan (ADR 0080)

Written 2026-12-10, before any run. Question: do `read_symbol` and the repeat-read guard
make Claude Code cheaper without breaking more rules or failing more tasks?

## Design

- **Tasks:** the 16 real-repository tasks of the import evaluation (IMPORT_PLAN.md),
  large rule set, same frozen commits, checks and prompt. No task is added or dropped.
- **Conditions (paired, same task and rep, order shuffled with a fixed seed):**
  - `bitroot`: the next release with `BITROOT_SAVE` unset (today's behaviour);
  - `bitroot-save`: the same release, `bitroot hook install --tools`, `BITROOT_SAVE=on`.
- **Reps:** 3, so 96 runs. Agent and model pinned as in the import evaluation.

## Measures (decided now)

- **Primary:** total input tokens per run (input + cache creation + cache read), as the
  median of the 48 paired ratios save / no-save.
- **Guards:** rules broken (import checks) and tests failed, summed over all runs.
- **Mechanism:** times the guard refused a read, times the agent insisted, and
  `read_symbol` calls, so a saving can be traced to what caused it.

## Verdict rule

- **Supported:** median ratio at or below 0.85 (15% or more saved), rules broken no more
  than 2 above `bitroot`, tests failed no more than 1 above.
- **Not supported:** anything else. It is reported as measured either way, with the rows
  in `docs/benchmarks/real-save.jsonl`, and the features stay opt-in.

## Pilot first (not scored)

The import evaluation's 4 pilot tasks, 1 rep each, both conditions. It checks only that
the guard fires and `read_symbol` is offered; if the guard never fires and the tool is
never called, the full run is not made and that is reported instead.

## Honest limits

One agent, one model, 16 tasks from 2 repositories. A competitor's published numbers come
from other tasks and judges, so this plan does not compare against them; it only says
whether these two features save tokens on our frozen tasks.

## Pilot result (2026-12-10): full run not made

Rows: `docs/benchmarks/save-pilot.jsonl` (4 tasks, 1 rep, both conditions).

- The hooks fired on every Read (checked in the transcripts), but **no session re-read a
  file**, so the guard refused nothing. `read_symbol` was called once in 17 reads.
- Input tokens with saving on were higher in 3 of 4 pairs (median ratio 1.27); rules
  broken 3 vs 1. With 4 single runs this is noise, but nothing points to a saving.
- The 11% repeat-read figure in ADR 0080 counted any second Read of a path, including
  other ranges of a long file; same-range re-reads of an unchanged file are rare in these
  one-prompt tasks. Multi-turn sessions may differ; that is not what this plan tests.

By the letter of the stop rule (guard never fired *and* tool never called) the full run
could go ahead, since the tool was called once. It was not run: the mechanism had nothing
to act on, so 96 runs would measure noise. The features stay opt-in.

**Where BitRoot's extra tokens actually come from** (import evaluation, 48 runs per cell,
medians): first turn 10.7k tokens with BitRoot vs 7.2k with no rules, and 17 turns vs 14.
The briefing is about 600 tokens; most of the 3.5k is the MCP tool list, re-sent on every
turn. That fixed per-turn cost, and the extra turns spent on BitRoot's tools, are the
next thing to measure (a hook-only condition without the MCP server).
