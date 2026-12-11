# Rank fix: file-named rules stay on their file; ties go to the task's code (ADR 0088)

Fixed 2026-12-12, before the code.

## Why

In the long-session evaluation (ADR 0084) BitRoot broke a rule in 10 prompts against
CodeGraphTool's 7. The gap is two rules BitRoot never briefed (replayed offline with
0.1.0b20, which still misses both):

- P9 "UI primitives come from @makeplane/propel" on `plane-module-overdue-badge`: the
  4 slots for rules about UI changes were filled by rules about one named file ("Props
  of components in apps/web/…/modal.tsx …") and ties are broken by title, so "UI …"
  sorted last.
- P4 "Views that change an issue record it with issue_activity.delay" on
  `plane-label-merge`: lost to rules that share a word with the task ("label").

## Changes under test

1. A rule whose title names a project file is about that file: it is not also a rule
   about a kind of change because a kind word appears in its title.
2. Rules about a kind of change that tie on score are ordered by whether their anchors
   are near the task's code (same file, then same directory), before the title.

## Checks, in order

1. **Replay (development data):** the two Plane sessions' prompts through the hook,
   offline. Bar: P4 is briefed on `plane-label-merge` and P9 on
   `plane-module-overdue-badge`.
2. **Offline recall, all 9 suites × (small, scale, import bare, import named), against
   ADR 0087's "after" rows** (`docs/benchmarks/qa-2026-12/`). All are development sets
   by now. Bars, summed over all runs: target hits not lower; applicable rules shown
   at most 2 lower; false positives at most 5 higher.
3. **Agent pilot**, only if 1 and 2 pass: sessions `plane-a` and `plane-b`, condition
   `bitroot`, 3 runs each, a wheel built from the change, everything else as
   `SESSION_PLAN.md`. Work dir `~/.cache/bitroot-eval/rankfix`; rows
   `docs/benchmarks/rankfix-pilot.jsonl`. Compared with the same sessions in
   `session.jsonl` (BitRoot 9/24 prompts broke a rule, CodeGraphTool 5/24; BitRoot median
   session 1,840,302 tokens). Bars: at most 6/24 prompts break a rule (CodeGraphTool + 1),
   and median session tokens at most 1.10× before.

All met: keep it. Otherwise report as measured and revert. Six sessions per condition
is a pilot: no claim beyond these sessions.

## Outcome (2026-12-12): not met, reverted

1. **Replay:** half met. P9 was briefed on both Plane UI prompts; P4 was still not
   briefed. P4 shares only "issue" with its task and is anchored to a background task
   the task's code does not reach, so it scores below the floor; nothing in this
   change could reach it.
2. **Offline recall** (rows `docs/benchmarks/rankfix/`, compared with
   `qa-2026-12/after-*` on the 28 runs that have a baseline): target hits 185 → 178
   (bar: not lower), applicable rules 654 → 559 (bar: at most 2 lower), false
   positives 1270 → 1288 (bar: at most 5 higher). **All three bars missed.** The loss
   is mostly change 1: many rules that name a file are still rules about a kind of
   change (the suites' "applies to" rules), and taking them off that list drops them.
3. **Agent pilot:** not run, as the plan requires.

The code is reverted. The two misses stay open: a tie-break by closeness alone may
still help P9 and needs its own plan; P4 needs a link from issue views to the activity
task, which neither ranking change gives.
