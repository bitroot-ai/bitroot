# ADR 0066: Imported ADRs take at most half the rule slots; tasks about newer versions imply the network

- **Status:** Accepted (measured on an eighth held-out set, frozen in `53a0fe6`; its
  primary bar was not met)
- **Date:** 2026-12-09

## Context

In the multi-session memory evaluation (ADR 0065), the hand-written rule "No network
calls and no AI models in the core" never reached the briefing for "Add `bitroot
version --check`, which tells the user whether a newer BitRoot release is available".
It was not even in the top 40. Two causes:

1. The task implies the network without saying it. The "calls to other systems"
   concern (ADR 0036) had no cue for "newer", "latest", "published" or "online", and
   its search words did not include "network".
2. BitRoot's tree has 36 imported ADRs. Long documents match a task on everyday words
   ("version", "check", "release") and took all 8 rule slots.

## Decision

- **Imported decision records take at most half the rule slots** (`RECORD_SHARE`)
  while other rules qualify. A record is a decision from `bitroot memory import`
  anchored only to a file in an ADR folder. Records held back fill any slots left
  over, so a repository whose only rules are ADRs still sees them.
- **The "calls to other systems" concern gains cues** `online, internet, server(s),
  newer, newest, latest, published, upstream, connection`, and its search adds
  `network internet offline`. General software vocabulary. The author had seen the
  eighth set's tasks when choosing them; "newer" and "published" appear in one of its
  tasks.

## Measured

Eighth held-out set (nursery, 14 hand-written rules through CLAUDE.md, 40 generated
ADRs), pre-registered before the change:

| Variant | Before | After |
|---|---|---|
| Small (no ADRs) | 5/8 | 5/8 |
| Scale (40 ADRs) | 4/8 | 5/8 |

- Bar 1, at least 6/8 at scale and above the baseline: **not met** (5/8).
- Bar 2, scale no lower than small less one: met (5 against 5).
- The task the change targets ("newer price list") now finds its rule at scale. The
  three misses are the same with and without ADRs (an integer-money rule for a
  percentage discount, a stock-ledger rule for two tills selling the last pot, a
  form-validation rule for a postcode on the website): concern matching, not crowding.

Regression checks: the seven earlier sets at scale and the seventh set through import
keep their target hits (8, 5, 7, 8, 8, 8, 7; import 6 and 6). All applicable rules
shown moved by at most one either way. The pre-registration named the first set's
import variants; the recorded import results are on the seventh set, so those were
compared instead.

On the evaluation's BitRoot tree, the network rule is now second of eight.

## Consequences

- A team's own rule can no longer lose every slot to long imported documents.
- Concern matching still misses implied rules about money, concurrency and input
  validation; that is the next ranking problem, for a ninth set.
