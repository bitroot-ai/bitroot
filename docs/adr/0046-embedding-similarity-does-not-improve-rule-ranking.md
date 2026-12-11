# ADR 0046: Embedding similarity does not improve the briefing's rule ranking; not adopted

- **Status:** Accepted (a measured negative result; no product change)
- **Date:** 2026-12-07

## Context

P1.5 is not met. After ADRs 0041, 0043 and 0044, across the six recall sets at ~300
rules (all of them now development sets):

- the target rule is in the briefing for 42 of 48 tasks (8, 5, 7, 6, 8 and 8 of 8);
- 149 of 209 applicable rules are shown, and 322 of the 522 rules shown do not apply;
- rules about changes in general that apply: 54 of 66 shown (22 of 34 on the fourth set).

A diagnosis of every candidate rule's score parts on all six sets found:

1. **Most false positives share words with the task.** 264 of the 296 inapplicable
   rules shown had a text match, not only an anchor. An example is "Tax periods run
   from 1 in April to 12 in March" for "correct March's payroll". A per-file measure of
   how distinctive the shared words are did not separate them. Of the matches it rated
   distinctive, 19% applied; of those it did not, 14%.
2. **The six target misses are rules whose meaning matches the task in other words.**
   - "Purge the CDN whenever a published page changes" for a story "already live";
   - "A reader gets at most three push alerts a day" for a breaking-news alert;
   - "Changes made after a legal complaint are recorded as corrections" for a lawyer's
     letter;
   - "A status set by hand writes an audit entry", which is never a candidate;
   - "Schema changes always come with a migration", missed on two tasks where a field
     becomes required.
3. **General rules lose slots to conditional ones.** On the fourth set, rules such as
   "Docker image changes always pin the base image by digest" take the slots of rules
   that apply to every change (`make check`, docstrings).

ADR 0007 kept embeddings out "only if a measured evaluation shows lexical + graph
ranking is insufficient". These sets show it is insufficient, so embeddings were tried.

## What was tried

`scripts/embedding_probe.py`, on the six development sets at the scale variant. The model
is `BAAI/bge-small-en-v1.5` through `fastembed` 0.9.1: 384 dimensions, 64 MB on disk,
run locally. It embeds each task (with the model's query prefix) and each rule (title
and body). Similarity is a z-score over all of a project's rules for that task.
BitRoot was not changed: the ranking is patched inside the script.

**Similarity on its own.** An applicable rule is more similar to its task than an
inapplicable one 77.8% of the time (mean AUC over tasks). Ranked by similarity alone,
the target rule is in the top 8 for 34 of 48 tasks; the current ranking's briefing
holds it for 42.

**In the ranking:** 20 variants, five ways of using similarity:

| Variant (best of its kind) | Target | Applicable shown | False positives / shown | Process rules |
|---|---|---|---|---|
| Current ranking | **42 / 48** | **149 / 209** | 322 / 522 | 54 / 66 |
| Boost similar rules (`add=1.0`) | 42 / 48 | 140 / 209 | 343 / 535 | 55 / 66 |
| Boost, plus the 20 most similar as candidates | 41 / 48 | 137 / 209 | 351 / 539 | 55 / 66 |
| Scale the score by similarity (`mult=0.2`) | 41 / 48 | 146 / 209 | 320 / 518 | 54 / 66 |
| Rank fusion (`rrf=10`, weight 0.5) | 42 / 48 | 147 / 209 | 324 / 522 | 55 / 66 |
| General rules ordered by similarity | 41 / 48 | 148 / 209 | 320 / 522 | 53 / 66 |
| General rules dropped when dissimilar (z < 0) | 40 / 48 | 134 / 209 | **303 / 490** | 39 / 66 |

Raw rows, all 20 variants: `docs/benchmarks/embedding-probe-adr0046.jsonl`.

**What happened:**

- No variant raises target recall above 42/48, and every variant shows fewer
  applicable rules than the current ranking. Six variants show fewer false positives;
  each of them also loses applicable rules.
- Similarity finds three of the six misses: `push-cap` ranks 1st, `legal-correction`
  2nd and `audit-manual` 7th. With a boost large enough to bring them in, it pushes
  out three rules the current ranking finds: `tz`, `image-licence` and `r-pence`.
- The other three misses rank 50th, 96th and 113th by similarity. Purging a CDN when a
  headline changes, or writing a migration when a field becomes required, is an
  inference about what the change involves. The text does not resemble the rule.
- Rules about changes in general ("ships with a test", "run make check") do not
  resemble any task. Filtering them by similarity loses 15 of the 54 shown.
- The one gain is precision when dissimilar general rules are dropped: 19 fewer false
  positives. But it loses 15 applicable rules and 2 targets.

Two runs of the probe give identical totals for every variant. In 5 of 1,008 task rows
they show a different false positive where scores nearly tie. The product ranking
itself gave the same briefings under three hash seeds (sixth set).

## Decision

1. **Do not add embeddings to BitRoot.** On the measured sets they do not improve the
   ranking. They would add about 70 MB and a model download to every install. The
   README's "no models or embeddings" stays true.
2. Keep `scripts/embedding_probe.py` so the result can be reproduced, or rerun with
   another model. The model and `fastembed` are needed only for the probe (through
   `uv run --with fastembed`), not as project dependencies.
3. A larger model (for example `bge-base`, about 210 MB) or a cross-encoder reranker was
   not tried. Either would mean a larger download per install. Given that half the
   misses need an inference rather than resemblance, a better model is unlikely to close
   the gap. That is a judgement, not a measurement.

## Consequences

- P1.5 stays open. What remains:
  - general rules that apply to every change must get their slots ahead of conditional
    ones (the fourth set's 22/34);
  - rules that apply by inference ("a field becomes required" means a schema change).
- Neither is a word-matching or similarity problem. The next step is the rules
  themselves: their scope, meaning what kind of change they apply to (any change,
  schema changes, Docker changes). Scope can be written when a rule is recorded and
  inferred from its wording on import. The briefing then selects rules by the kinds of
  change a task's code involves.
- The six recall sets remain development sets. Any change for this is measured on a new
  held-out set frozen before it is written.
