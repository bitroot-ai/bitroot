# Pinned rules: a small set briefed on every first prompt (plan, ADR 0092 if built)

Fixed 2026-12-12, before the code.

## Why

In the long-session evaluation (`docs/benchmarks/session.jsonl`, 48 prompts per
condition) BitRoot's 10 broken prompts were all on three rules: P4 (views that change an
issue record it with `issue_activity.delay`) 6 times, P9 (use the design-system
components) 3 times, B8 once. Ranking rarely surfaces P4 and P9 because they share few
words with task text, and three ranking fixes (ADRs 0090, 0091 and the earlier RANKFIX)
missed their bars. A team usually knows which few rules apply everywhere; letting it say
so may do better than trying to rank them.

The rules file broke the same two rules too (P4 5 times, P9 3), so showing a rule does
not guarantee it is followed. Pinning can fix only the "never shown" part of the gap.

## Change under test

- A rule can be marked pinned (`bitroot memory pin <id>` / `unpin`, stored as the
  `pinned` tag; the memory keeps its own provenance). At most 3 pinned rules per
  project; a fourth is refused with a message.
- The first briefing of a session always includes the pinned rules, in addition to the
  ranked ones and before them. Later prompts follow the existing delta rule (not
  repeated).
- Pinned rules do not count against `MEMORIES_PER_FILE` or the number of ranked rules,
  so ranking is unchanged. Nothing is pinned automatically. (As built, they do share the
  briefing's character limit, so later rules may be cut to titles; see Outcome.)

## What this evaluation can and cannot show

The pins for the pilot (P4, P9) are chosen from the same results that motivated the
change. The pilot can show the mechanism works on Plane; it cannot show that teams pick
the right pins on another repository. It is reported as development data, not as
confirmation. A confirmatory run needs a repository where the pins are chosen before any
session runs.

## Checks, in order

1. **No regression when nothing is pinned.** Offline recall, 28 runs, against a fresh
   baseline at the current commit. Bar: every summed number (target hits, applicable
   rules, false positives, rules shown) identical.
2. **Replay (development data):** Plane sessions through the hook with P4 and P9 pinned.
   Bar: both appear in the first briefing of every Plane session, and briefing size
   grows by at most the two pinned rules' tokens.
3. **Agent pilot**, only if 1 and 2 pass and the owner approves the usage: the Plane half
   of the long-session evaluation (24 prompts, same tasks, commits and agent version),
   BitRoot with P4 and P9 pinned. Bars, against BitRoot's existing Plane rows:
   - P4 + P9 breaks lower than today's 9, and not higher than the rules file's 8;
   - total broken prompts not higher;
   - median input tokens per session at most 5% higher, and still below the rules file.

All met: keep, write ADR 0092, and say in the README that pinning is measured on
development data only. Otherwise report as measured and revert.

## Outcome (2026-12-12): checks 1 and 2 met, pilot bars missed; reverted

Rows: `docs/benchmarks/pinned/`.

1. **No regression:** met. Nothing pinned, 28 runs against `rulescap/baseline/`
   (same code path since 1ae9086): target hits 186, applicable 654, false positives
   1252, rules shown 2187, all unchanged; all 224 briefings identical to the character.
2. **Replay:** met. With P4 and P9 pinned, both appear in the first briefing of
   plane-a and plane-b; prompts 2–4 are identical to the unpinned run. First
   briefings: plane-a 1966 → 2336 characters, plane-b 2419 → 2434. The briefing
   keeps its size limit, so on plane-b four ranked rules were cut to their titles
   (one more ranked rule fit in); no ranked rule was dropped. This cost is not in the
   bar and the pilot should watch it.
3. **Agent pilot:** bars missed (see the result after the amendment).

### Amendment (2026-12-12, before any pilot prompt)

The existing Plane rows were made with the frozen 0.1.0b15 wheel; pinning exists only in
the current build, which also carries every ranking change since. Comparing against
those rows would not isolate pinning. With the owner's approval the pilot runs 48
prompts instead of 24: the same 24 Plane prompts (2 sessions × 4 prompts × 3 reps), on
the current build (0.1.0b20 checkout, `scripts/real_eval_pinned.py`), once unpinned and
once with P4 and P9 pinned, arms alternating per session. Tasks, commits, rules, checks,
prompt, model and Claude Code version are those of the session evaluation. The bars
become, pinned against unpinned:

- P4 + P9 breaks lower than unpinned, and not higher than the rules file's 8;
- broken prompts not higher than unpinned;
- median input tokens per session at most 5% above unpinned, and below the rules
  file's Plane median (2,097,717 from `session.jsonl`).

The code is kept because it changes nothing until a rule is pinned (check 1). The ADR
and README wait for the pilot, as planned.

### Pilot result (2026-12-12)

Rows: `docs/benchmarks/pinned/pilot/pinned-pilot.jsonl` (48 prompts, all exited 0).

| | Unpinned | Pinned | Bar |
|---|---|---|---|
| P4+P9 breaks | 9 | 9 | lower than unpinned and ≤ 8: **missed** |
| Broken prompts (of 24) | 11 | 9 | not higher: met |
| Median input tokens per session | 1,655,026 | 2,141,240 (+29%) | ≤ +5% and below 2,097,717: **missed** |

Pinning the two most-broken rules did not reduce how often they were broken, and the
sessions cost 29% more input tokens. As fixed above, the pinning code is reverted (no
ADR). Three reps per arm is small: the two fewer broken prompts are within noise and
are not claimed. A later attempt would need a different mechanism (for example, a
reminder at the moment the agent edits the file a rule covers), not a louder briefing.

