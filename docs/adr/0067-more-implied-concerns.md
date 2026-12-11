# ADR 0067: More implied concerns: money figures, things happening at once, people's input

- **Status:** Accepted (measured on a ninth held-out set, frozen in `7f0d9c6`; its
  primary bar was **not met**, by a wide margin)
- **Date:** 2026-12-09

## Context

After ADR 0066, the eighth set still missed three target rules with or without
imported ADRs. Each task implied a concern without the words BitRoot's concern table
(ADR 0036) looks for: "10% off" (money), "two tills cannot both sell the last pot"
(changes at the same time), "enter their postcode on the website" (input from people).

## Decision

Widen the concern table, tuned on the eighth set (now a development set):

- **Money:** cues `cheaper, rate(s), tariff, fare(s), salary, wage`, and a pattern for
  figures such as `50%` or `£5`.
- **New, things that happen at the same time:** cues such as `concurrent(ly),
  simultaneous(ly), parallel, race, both, together, twice, oversell, overbook,
  double`; searched as `transaction concurrent lock atomic race`.
- **New, input typed or sent by people:** cues such as `enter(ed), type(d), input(s),
  form(s), submit(ted), field(s), website, upload(s)`; searched as `input inputs
  validate checked cleaned form forms sanitise`.

General software vocabulary; the author had seen the ninth set's tasks when choosing it
("fare" is a word the ninth set's project uses).

## Measured

| Set | Variant | Before | After |
|---|---|---|---|
| 8 (development) | small | 5/8 | 8/8 |
| 8 (development) | scale, 40 ADRs | 5/8 | 7/8 |
| **9 (held out)** | small | 2/8 | 3/8 |
| **9 (held out)** | scale, 40 ADRs | 2/8 | **2/8** |

- Held-out bar, at least 6/8 at scale and 2 more than the baseline: **not met**
  (2/8, unchanged).
- False positives at scale: 36 of 52 shown, unchanged.
- Regression checks: sets 1–7 at scale (8, 5, 7, 8, 8, 8, 7), set 7 through import
  (6, 6) and set 8 keep or raise their target hits.

## What this shows

A fixed table of cue words fits the tasks it was written from and does not carry to
new ones. On the ninth set the misses are tasks whose wording and rule wording both
fall outside the table: "remind riders the evening before" against "No texts or
pushes between 10pm and 7am" (the messages concern fires, but its search words do not
include "texts" or "pushes"); "close their account" against "anonymised, never
deleted"; "how long ... waiting" against "Store moments in UTC". With 40 ADRs, the one
held-out gain (money) is lost to ADRs again.

The change is kept: it helps the cases it was written for and costs nothing measured.
It is not evidence that implied rules are solved. Growing the table further is unlikely
to pass a fresh held-out set; a different approach is needed (for example matching
rules to the code a task will touch, or letting the agent fetch rules by concern), each
with its own frozen set. Scorecard step 4 stays open.
