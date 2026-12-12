# The per-file cap ignores the rules file a rule was imported from (ADR 0091)

Fixed 2026-12-12, before the code.

## Why

Rules imported by `bitroot setup` are anchored to the rules file they came from
(`CLAUDE.md`) as well as to the files they name. The briefing allows at most
`MEMORIES_PER_FILE` (3) rules per anchored file, so the 300 imported Plane rules count
as rules about one file: after three, no other imported rule can be chosen however it
scores. Traced on the long-session replay: P4 ("Views that change an issue record it
with issue_activity.delay") is anchored through the existing call-site link
(`issue_activities_task.py`, which `api/views/issue.py` uses) but is dropped by the cap
on `CLAUDE.md`. A rules file says nothing about which code a rule is about (ADR 0048).

## Change under test

The per-file cap counts only anchors that are not rules files (`is_rules_file`).
Nothing else changes: same scores, floor, limits and caps on code files.

## Checks, in order

1. **Replay (development data):** Plane sessions through the hook, offline. Reported:
   whether P4 is briefed on `plane-label-merge`, `plane-comment-pin`,
   `plane-cycle-overdue-move` and P9 on `plane-module-overdue-badge`. Bar: P4 briefed on
   `plane-label-merge`.
2. **Offline recall**, 28 runs, against a fresh baseline at the current commit. Bars,
   summed: target hits not lower; applicable rules shown at most 2 lower; false
   positives at most 5 higher.
3. **Agent pilot**, only if 1 and 2 pass and the owner approves the usage (as RANKFIX).

All met: keep. Otherwise report as measured and revert.

## Outcome (2026-12-12): not met, reverted

Rows: `docs/benchmarks/rulescap/{baseline,after}/` (baseline re-run at 1ae9086).

1. **Replay:** not met. P4 was briefed on `plane-blocked-open` (prompt 1 of plane-a,
   so the session already had it; later prompts are briefed only with rules not given
   earlier) and on `plane-cycle-late-additions`, but not on `plane-label-merge`. P9 was
   briefed on `plane-blocked-open`, not on `plane-module-overdue-badge`.
2. **Offline recall** (28 runs, summed): target hits 186 → **195**, applicable rules
   654 → **701**, false positives 1252 → **1439** (bar: at most 5 higher), rules shown
   2187 → 2457. Every change is in the imported-rules runs (recorded-rule runs
   unchanged). **False-positive bar missed.**
3. **Agent pilot:** not run.

Reverted. The cap on the rules file was hiding real recall (+9 target rules, +47
applicable), but the slots it kept empty fill with off-task rules when lifted. A
variant that lifts this cap while holding imported rules to the slots they get today
needs its own plan.
