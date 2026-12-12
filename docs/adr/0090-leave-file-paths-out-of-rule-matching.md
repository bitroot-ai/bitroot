# 0090 Leave file paths out of how rules match a task

Date: 2026-12-12
Status: rejected (offline recall bar missed, 2026-12-12; code reverted)

## Context

In the long-session evaluation (ADR 0084) BitRoot briefed every prompt, but the two
rules it missed (P4, P9) lost their slots to rules about one named file the task never
touches, matched only through words in that file's path ("date" in
`apps/web/components/readonly/date.tsx`). The task side already ignores file paths
(ADR 0031); the rule side indexed them in titles, bodies and anchor labels.

## Decision under test

Index a memory's search text without file paths; let the files it names reach a task
only through anchors. Plan and bars: `scripts/real_eval/PATHWORDS_PLAN.md`.

## Result

- Offline recall, 28 runs against a fresh baseline: target hits 186 → 185 (bar: not
  lower), applicable 654 → 654, false positives 1252 → 1239. Two target rules were
  lost because their only link to the task was a module name in their file
  (`notify.py`, `fares.py`).
- Plane replay: the path-matched rules left, other off-task rules replaced them; P4 and
  P9 still missing.

Rejected and reverted. The long-session gap is not this ranking bug alone.

## Consequences

- Module names in paths stay part of rule matching.
- Next candidates need a different signal: for P4, which views call
  `issue_activity.delay` (a call-site link to the rule's anchor); for P9, fewer generic
  "applies to UI changes" slots.
