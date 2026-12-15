# Edit-time reminders: briefed rules repeated right before an edit (plan, ADR 0092)

Fixed 2026-12-12, before the code.

## Why

The pinned pilot (PINNED_PLAN.md) showed that P4 and P9 are broken although they are in
the briefing: 9 breaks with and without pinning, in 24 Plane prompts each. Showing the rule
more loudly at the start did not help. This tests showing it at the moment of writing.

## Change under test

ADR 0092: with `BITROOT_REMIND=on`, a `PreToolUse` hook on Edit, Write and MultiEdit adds
up to 3 rules from this session's briefings that apply to the file's language (or to
every change), each at most once per user prompt. Nothing else changes.

## Setup

Same as the pinned pilot: the Plane half of the long-session evaluation (sessions plane-a
and plane-b, 4 frozen prompts each, 3 reps), same 300 rules, checks, prompt, model and
pinned Claude Code 2.1.323, the current BitRoot checkout in both arms. Arms, run fresh and
alternating per session (48 prompts):

- **plain**: BitRoot's prompt hook only (as in the pinned pilot's unpinned arm);
- **remind**: the same, plus the PreToolUse edit hook with `BITROOT_REMIND=on`.

`scripts/real_eval_remind.py`. The pins and the rules under watch (P4, P9) were chosen
from earlier results, so this is development data on Plane, not confirmation.

## Checks, in order

1. **Unit tests and no regression:** full suite, ruff, mypy clean; with
   `BITROOT_REMIND` unset the hook's output for every event is unchanged (tests).
2. **Smoke:** one Plane session with `BITROOT_REMIND=on`: the stream log shows at least
   one reminder naming a briefed rule before an edit, and no reminder repeats a rule
   within one prompt. If no reminder appears, stop and fix before the pilot.
3. **Agent pilot**, both arms fresh. Bars, remind against plain:
   - P4 + P9 breaks at most 4, and lower than plain;
   - broken prompts (any checked rule) not higher than plain;
   - median reported cost per session (`cost_usd`) at most 10% higher than plain.

All met: keep it opt-in, make it the default in the next release, say in the README
that it is measured on development data on one repository, and run a confirmatory
evaluation on a repository not used for tuning. Otherwise report as measured and leave
it off (or revert).

## Amendment after the smoke check (2026-12-12, before the pilot; bars unchanged)

Smoke: met as written (10 reminders before edits across 4 prompts, none repeated within
a prompt). But P4, which causes 6 of the 9 breaks, was never reminded: the briefing does
not choose it, and reminders only repeated briefed rules. So the pilot would test
nothing on P4. Change, decided before any pilot run:

- rules are also found by searching the edit itself (the file's folder and name plus
  the 30 most frequent identifiers in the text written), up to 10 hits;
- matched rules come first, then briefed rules anchored in the file's language,
  nearest first; a rule with no code anchor only when the edit's text matched it.

Offline replay of the smoke session's 23 edits (same tree, 300 rules): P4 is in the
reminder on at least one edit in every prompt, first on the view edits. Noise: rules
such as "Bugs in X are filed with the backend label" match generic words and fill
slots on some edits. Not tuned further on this data.

## What this cannot show

One repository, rules chosen from earlier results, 3 reps per arm: a difference of one
or two breaks is noise. Language-family matching may remind rules that do not apply;
the cost bar catches that only in aggregate.

## Outcome (2026-12-13): not met; reminders stay off

Rows: `docs/benchmarks/remind/pilot.jsonl` (48 prompts, 24 per arm, all exit 0).

| | Broken prompts | P4 + P9 breaks | Median cost per session | Reminders shown |
|---|---|---|---|---|
| plain | 10 | 9 (P4 6, P9 3) | $1.98 | 0 |
| remind | 9 | 9 (P4 7, P9 2) | $2.07 (+4.5%) | 156 |

Bars: P4 + P9 at most 4 and lower than plain, **not met** (9 vs 9); broken prompts not
higher, met; cost within +10%, met. Decision as fixed: leave reminders off.

Why: the P4 rule (record issue changes with `issue_activity.delay`) was in a reminder,
before an edit, in 5 of the 7 remind prompts that still broke it; the other 2 never got
it. So for this rule the failure is mostly the agent not acting on a rule it was just
shown, not BitRoot failing to find it. Repeating a rule at edit time did not change
that. Next ideas (not tried): a check after the edit that names the missing call, or
turning a hard rule into a test the agent runs.
