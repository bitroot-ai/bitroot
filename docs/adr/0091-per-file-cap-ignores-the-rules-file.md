# 0091 Let the per-file cap ignore the rules file imported rules come from

Date: 2026-12-12
Status: rejected (false-positive bar missed, 2026-12-12; code reverted)

## Context

Asked to link P4 ("Views that change an issue record it with issue_activity.delay")
to the views that call its anchor. The link already exists: briefings add rules
anchored to modules the task's code imports, and `api/views/issue.py` imports
`bgtasks/issue_activities_task.py`. P4 was dropped later, by the per-file cap: every
imported rule is also anchored to `CLAUDE.md`, so at most three imported rules could
enter a briefing, whatever their scores.

## Decision under test

The per-file cap counts only anchors that are not rules files. Plan and bars:
`scripts/real_eval/RULESCAP_PLAN.md`.

## Result

- Offline recall, 28 runs against a fresh baseline: target hits 186 → 195,
  applicable 654 → 701, false positives 1252 → 1439 (bar: at most 5 higher), rules
  shown 2187 → 2457. All changes in imported-rules runs.
- Plane replay: P4 briefed on two prompts of the sessions, not on `plane-label-merge`.

Rejected and reverted.

## Consequences

- The cap on the rules file is a hidden recall limit for imported rules: lifting it
  finds 9 more target rules on these suites, at 187 more false positives.
- A next variant could lift the cap but keep imported rules to today's number of
  slots, letting score rather than file order pick them. It needs its own plan.
