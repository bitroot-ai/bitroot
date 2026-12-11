# ADR 0043: Keep high-severity rules in the briefing ahead of the caps

- **Status:** Accepted (measured on a fifth held-out set, frozen in `9693d45`; its
  primary bar was not met)
- **Date:** 2026-12-07

## Context

In the full real-code evaluation (ADR 0040), at ~300 rules the briefing's caps dropped
rules that matter:

- B7 ("no network calls in the core", high severity) was cut by the per-file cap
  (`MEMORIES_PER_FILE = 3`) in all three of its runs.
- B1 was cut by the rule limit (8).
- BitRoot broke 5 of 30 high-severity checks, the rules file 0 of 31.

Rules had no notion of severity, so a team could not say which rules must never be
dropped for room.

## Decision

1. **Severity is a tag,** `severity:high` (`HIGH_SEVERITY_TAG`; `Memory.high_severity`).
   A tag needs no schema change, is exported and loaded with the memory, and can be
   listed with `bitroot memory list --tag severity:high`.
2. **How rules get it:**
   - `bitroot memory add ... --severity high`.
   - Import: a rules-file section is high severity when it uses capitalised emphasis
     (`NEVER`, `MUST`, `MUST NOT`, `IMPORTANT`, `CRITICAL`), says "severity: high" or
     "high severity", or has a heading about security or critical rules
     (`memory_import.is_emphasised`). Lower-case "never" does not count. Re-importing
     an unchanged section whose severity changed supersedes it.
3. **Ranking** (`services/search.py`):
   - Relevant high-severity rules are taken first, before the per-file cap and the
     limit apply. "Relevant" means they passed the usual score floor.
   - At most half the limit (4 of 8) is taken this way, so high-severity rules cannot
     fill the briefing.
   - The rest are chosen as before and count against the per-file cap, after the
     high-severity ones.
4. **The briefing labels them,** `- constraint (high severity): …`, and lists them
   first, so the character budget keeps their full text.

## Results

The fifth held-out set (`scripts/recall_holdout5/`, dispensary) was frozen before this
change, with its bar written down. Recorded once before the change and once after;
offline, no agent.

| Scale (320 rules) | Before | After |
|---|---|---|
| High-severity recall (primary) | 9 / 14 | **11 / 14** |
| Target rule in the briefing | 7 / 8 | **8 / 8** |
| All applicable rules shown | 34 / 50 | 35 / 50 |
| False positives / rules shown | 38 / 80 | 36 / 80 |
| Median briefing | 1,696 chars | 1,797 chars |

| Small (40 rules) | Before | After |
|---|---|---|
| High-severity recall | 12 / 14 | 12 / 14 |
| Target rule in the briefing | 8 / 8 | 8 / 8 |
| All applicable rules shown | 39 / 50 | 39 / 50 |
| False positives / rules shown | 31 / 80 | 30 / 80 |

How this compares with the pre-registered bar:

- **High-severity recall at least 13/14: not met** (11/14).
- Target hits at least 7/8: met (8/8).
- All-applicable recall no lower than before: met (35/50 against 34/50).

**What the change fixed:** the two misses it was built for, rules that were candidates
but cut for room. `l-warnings` in `welsh-labels` was the task's target rule, cut by the
per-file cap behind notes on `labels.py`. `n-no-medicine` in `cd-delivery` was cut too.

**What it did not:** three applicable high-severity cases are still missing:

- `c-register` (`controlled.py`) for an emergency supply;
- `pt-logs` (`patients.py`) for a batch recall and for a history endpoint.

*Corrected the same day, after a debug run on this (now development) set.* A first
version of this ADR said these rules were never candidates. That was wrong. With the
floor and caps switched off for diagnosis, all three pass the score floor (0.3), as
anchor-only matches on modules the task's code uses. They lose to **other
high-severity rules that do not apply** to the task but sit on code it reaches:
`pt-logs`, `a-role`, `d-allergy` and `d-final-check` take the four protected slots in
`emergency-supply`, and `c-register` comes eighth among high-severity rules. Protecting
"relevant" high-severity rules protects whichever ones the ranking puts first, and for
anchor-only matches it cannot tell the applicable ones from the rest.

**Regression checks** on the four earlier sets at scale (development sets, no tags, so
the ranking path is unchanged for them): identical to ADR 0041. That is 8/8, 5/8, 7/8
and 6/8, and process-rule recall is still 22/34. Raw rows:
`recall-holdout{,2,3,4}-scale-adr0043.jsonl`.

## Consequences

- A rule a team marks high severity, and that the ranking finds relevant, now reaches
  the first briefing even on a crowded file.
- When a task's code reaches several modules with high-severity rules, the ranking
  cannot tell which of them apply: anchor-only matches score alike, and the four
  protected slots go to the first by score. Telling them apart is a precision
  problem, the next retrieval work, not candidate generation.
- Severity depends on teams marking it. Imported rules get it only from written
  emphasis, which some teams overuse (every section says "IMPORTANT"). The half-limit
  share bounds the damage.
- The fifth set is now a development set.
