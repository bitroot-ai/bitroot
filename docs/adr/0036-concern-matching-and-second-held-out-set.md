# ADR 0036: Matching rules to the concerns a task implies, and a second held-out set

- **Status:** Accepted
- **Date:** 2026-12-05

## Context

The first held-out recall set (ADR 0035) scored 6/8, below the M1 target of 7/8. Both
misses were rules a task needs through meaning rather than shared words: "remember when
that happened" needs the time-zone rule, and "the URL comes from LAB_WEBHOOK_URL" needs
the configuration rule. The tuning set's (shopcore's) two misses at 300 rules were of
the same kind.

## Decision

**A fixed concern thesaurus** (`domain/search.py`, `_CONCERNS`, commit `7123af8`).
Twelve engineering concerns: time, configuration, errors, identifiers, money, outbound
calls, logging, personal data, deletion, access control, stored data, and messages.
Each concern pairs cue words with an expansion query. Three patterns also cue one: an
upper-case `ENV_NAME`, a `*_at`/`*_on` field, and an `*_id` field. For every concern a
task cues, the briefing runs one extra memory search with the expansion. A rule found
that way scores `CONCERN_WEIGHT` (0.6) times its text score, if that beats its direct
text score. Its reason then reads "the task involves time" (or whichever concern it
was). The list is hand-written and deterministic, with no model in the core.

Tried and dropped during development:

- A relative floor, which cut rules scoring under a share of the best one. At 0.5 it
  cost shopcore 3 hits; at 0.35 it still cost hits. Removed.
- A discount for rules that only match through an anchor. No effect. Removed.
- `CONCERN_WEIGHT` was steady from 0.5 to 0.7. 0.7 gave the development set 8/8, but
  0.6, the value chosen before the sweep, was kept rather than pick the peak.

## Results

**Development sets** (both looked at while building this, so these are tuned numbers):

| Set | Rules | Before | After |
|---|---|---|---|
| shopcore (tuning) | 20 | 8/8 | 8/8 |
| shopcore (tuning) | 300 | 6/8 | 8/8 |
| clinicbook (held-out set 1, now development) | 38 | 6/8, 39 of 64 FP | 7/8, 34 of 64 FP |
| clinicbook | 294 | 6/8, 39 of 64 FP | 7/8, 35 of 64 FP |

**Second held-out set** (`scripts/recall_holdout2`, newsdesk, frozen in `b4c3d30`
before any run, each variant run once; raw output in
`docs/benchmarks/recall-holdout2-{small,scale}.jsonl`; measured 2026-12-05):

| Variant | Target rule in briefing | Applicable rules shown | False positives | Median briefing |
|---|---|---|---|---|
| small (38 rules) | **5/8** | 12/18 | 45 of 64 shown | 1,394 chars |
| scale (294 rules) | **5/8** | 12/18 | 47 of 64 shown | 1,436 chars |

**The M1 criterion (at least 7/8 on a held-out set) is not met.** On new rules and
tasks the ranking did worse than on either development set, so the development gains
should not be read as general.

Misses, the same three in both variants:

- **fix-headline** ("fix a typo in the headline of a story already live"). Missed: purge
  the CDN after changing a published page, anchored to `cache.py`. `articles.py`, which
  the briefing points to, imports `cache`, but rules anchored to `articles.py` and
  `revisions.py` filled the slots. This is ADR 0035's imported-module weakness again;
  the concern list has no "cache" concern to rescue it.
- **breaking-alert** ("notify everyone who has the app installed"). Missed: at most
  three push alerts a day, anchored to `push.py`. No word links "notify" or "app
  installed" to "push alert", and the code pointers never reached `push.py`.
- **lawyer-letter** ("a lawyer's letter about a paragraph"). Missed: changes after a
  legal complaint are corrections. "Lawyer" does not match "legal". In the scale
  variant "letter" and "story" pulled in generated rules on the `letters` and
  `budgets` (story budget) modules.

False positives rose to 70–73% of rules shown, from 53–55% on the development set.
Every briefing still shows 8 rules.

Reading the results:

- 8 tasks is a small sample. 5/8 against 7/8 is two tasks short: that shows the target
  is not met here, not a precise measure.
- Six of the eight targets are concerns outside the thesaurus, by design (see the set's
  README). The three misses are all of those six. The thesaurus helps when a task's
  concern is on its list and does nothing otherwise. Growing the list to cover these
  misses would be tuning on this set.
- The same person wrote the ranking, the thesaurus and both held-out sets.

## Consequences

- The concern matching stays: it fixed real misses on two sets. Whether it changed
  anything on held-out set 2 was not measured (that would need a run without it). It
  is not enough for M1 and should not be presented as a general fix.
- What this set points at, without tuning on it:
  - Rules on modules the pointed-at code imports still lose to rules on the files
    themselves. This failed on both held-out sets.
  - Word-level matching cannot connect "notify" with "push alert" or "lawyer" with
    "legal". Human-written aliases on memories (ADR 0035) remain the deterministic
    option.
  - Filling every slot keeps false positives above half.
- Held-out set 2 has now been looked at. The next claim needs a third set, ideally
  written by someone other than the ranking's author.
