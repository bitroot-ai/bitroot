# ADR 0044: List the other high-severity rules on a task's code by title

- **Status:** Accepted (measured on a sixth held-out set, frozen in `9f1176b`; its
  primary bar was not met)
- **Date:** 2026-12-07

## Context

ADR 0043 keeps relevant high-severity rules ahead of the per-file cap and the limit,
up to four of the eight slots. On the fifth held-out set, three applicable
high-severity cases were still missing. A debug run (ADR 0043, corrected) showed that
all three were candidates above the score floor. They lost to other high-severity rules
on code the task reaches that did not apply. For rules that match only through their
anchors, the ranking cannot tell the applicable ones from the rest, and they score
alike.

The same diagnosis on the other development sets found the same pattern. The missed
target rules of the newsdesk set rank 11th to 27th. Of the gym set's two, one ranks
21st and one is never a candidate. So most misses are ranking losses, not rules never
found.

## Decision

After the ranked rules and the rules about changes in general, the briefing lists the
other high-severity rules anchored to code the task reaches (files it names, finds or
imports). These are rules that passed the score floor but were not chosen. Up to
`HIGH_TITLES = 8` of them, by score, are shown as title lines only, with no body:

    - constraint (high severity): Emails never contain pay amounts

The ranking cannot tell which of these apply; a title is enough for the agent to judge,
and costs about 60 characters. They are given the reason "high severity, on code this
task reaches" in context packages and MCP results.

## Results

The sixth held-out set (`scripts/recall_holdout6/`, paydesk) was frozen before this
change, with its bar written down. Recorded once before and once after; offline, no
agent.

| Scale (320 rules) | Before | After |
|---|---|---|
| High-severity recall (primary) | 9 / 12 | **10 / 12** |
| Target rule in the briefing | 8 / 8 | 8 / 8 |
| All applicable rules shown | 31 / 47 | 32 / 47 |
| False positives / rules shown | 43 / 79 | **57 / 95** |
| Most rules in one briefing | 10 | 15 |
| Median briefing | 1,601 chars | 1,741 chars |

| Small (40 rules) | Before | After |
|---|---|---|
| High-severity recall | 8 / 12 | 9 / 12 |
| Target rule in the briefing | 8 / 8 | 8 / 8 |
| All applicable rules shown | 31 / 47 | 32 / 47 |
| False positives / rules shown | 37 / 79 | 53 / 96 |

How this compares with the pre-registered bar:

- **High-severity recall at least 11/12: not met** (10/12).
- Target hits no lower than before: met (8/8).
- All-applicable recall no lower than before: met (32/47 against 31/47).

**Gained:** `b-once` in `fix-march`, a correction must not resend the bank file.

**Still missing:** `a-scope` ("endpoints check the caller belongs to the employer") in
`change-bank` and in `optout-app`. Both tasks say "in the app", and the rule is
anchored to `pay/api.py`. The ranking does reach `api.py`, but only weakly, so the rule
scores below the 0.3 floor and is not a candidate for the list.

**Cost:** 14 more rules shown that do not apply, at most 15 rules in one briefing, and
+140 characters at the median. In `bonus`, where no high-severity rule applies, the
briefing now lists seven of them.

**On the fifth set** (development, where the problem was diagnosed; not evidence):
high-severity recall went from 11/14 to 14/14. False positives went from 36 of 80 to 68
of 116, and the median briefing from 1,797 to 2,254 characters.

**Regression checks** on the first four sets at scale: unchanged. That is 8/8, 5/8,
7/8 and 6/8, and process-rule recall is still 22/34; none of them has high-severity
rules. Raw rows: `recall-holdout{,2,3,4,5}-scale-adr0044.jsonl`.

## Consequences

- Across two held-out sets frozen in advance, both severity changes moved their
  primary measure (9 to 11 of 14, and 9 to 10 of 12) but neither met its bar. Each
  remaining miss has a cause that recall changes of this kind cannot reach: rules on
  code the task reaches only weakly.
- Recall is now bought with precision: more than half of the rules shown do not apply
  on every set. Listing titles is cheap per rule, but the briefing is getting longer
  and noisier. The real-code evaluation (ADR 0040) showed that the agent acts on what
  the first briefing says, so noise is not free.
- Further recall work through more slots or titles is not worth repeating. Next,
  retrieval needs a better signal of which rules apply (precision), or this line of
  work should pause for the release and the interviews.
- The sixth set is now a development set.
