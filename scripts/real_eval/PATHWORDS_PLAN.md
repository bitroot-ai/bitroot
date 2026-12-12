# Path words: rules match a task by what they say, not by the file paths they name (ADR 0090)

Fixed 2026-12-12, before the code.

## Why

In the long-session evaluation (ADR 0084) every later prompt was briefed (an earlier
note in the scorecard work said otherwise; the transcripts show a delta briefing on
each prompt). The two rules BitRoot missed, P4 and P9, lost their slots to rules about
one named file the task never touches. Replaying with today's code (0.1.0b20 + ADR 0089)
the "Overdue badge" task's top text matches are "No module-level mutable state in
apps/web/components/readonly/date.tsx" and "Exported functions in
apps/web/components/readonly/date.tsx ...": they share only "date", and only through
the file path. The task side already drops file paths and matches them through anchors
(ADR 0031); the rule side indexes path words in its title, body and anchor labels.

## Change under test

A memory's search document leaves out file paths: path tokens are removed from its
title and body, and anchor labels that are paths are not indexed. A rule about a file
still reaches a task through its anchor (the file is in the task's code, mentioned, or
imported by it). Search-index version bump so existing documents are rebuilt.

## Checks, in order

1. **Replay (development data):** the two Plane sessions through the hook, offline
   (`replay.py` as for RANKFIX). Bar: on `plane-module-overdue-badge` and
   `plane-label-merge` no rule is briefed as "matched the task" whose only shared
   words with the task come from a file path. P4/P9 briefed is reported, not a bar.
2. **Offline recall**, all suites × (small, scale, import bare, import named) that have
   an `after-*` row in `docs/benchmarks/qa-2026-12/` (28 runs). Bars, summed: target
   hits not lower; applicable rules shown at most 2 lower; false positives at most 5
   higher.
3. **Agent pilot**, only if 1 and 2 pass and the owner approves the usage: as RANKFIX
   check 3 (plane-a and plane-b, BitRoot, 3 runs each).

All met: keep. Otherwise report as measured and revert.

## Outcome (2026-12-12): not met, reverted

Baseline re-run at c5095ab (after ADR 0089), not the older `qa-2026-12/after-*` rows,
because ADR 0089 changed the code searches that anchor rules. Rows:
`docs/benchmarks/pathwords/{baseline,after}/`.

1. **Replay:** half met. The two `readonly/date.tsx` rules left the "Overdue badge"
   briefing, but other off-task rules took the slots ("Boolean helpers in date are
   named is_… or has_…", "Bugs in label are filed with the backend label",
   "apps/web/components/onboarding/root.tsx is performance-sensitive"). P4 and P9 were
   still not briefed.
2. **Offline recall** (28 runs, summed): target hits 186 → **185** (bar: not lower),
   applicable rules 654 → 654, false positives 1252 → 1239, rules shown 2187 → 2180.
   **Target bar missed.** Lost: `t-quiet` on recall_holdout9 "pass-ending" (small and
   scale) and `t-cents` on "early-cheaper" (import named); gained: `push-cap` on
   recall_holdout2 "breaking-alert", `a-soft-delete` on recall_holdout4
   "member-export". Both lost rules reached their task only through a module name in
   their file (`bikes/notify.py`, `bikes/fares.py`): path words are noise for rules
   about one file and signal for module names.
3. **Agent pilot:** not run.

The code is reverted. What the replay shows: once path noise is gone, the 300-rule set
has more off-task rules waiting. The long-session misses are not a single ranking bug;
P4 needs a link the index does not have (views that call `issue_activity.delay`), and
P9 competes with many low-value "applies to UI changes" rules.
