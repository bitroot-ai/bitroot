# ADR 0047: Give rules a scope, every change or kinds of change

- **Status:** Accepted (measured on a seventh held-out set, frozen in `d2d5865`. P1.5's
  acceptance was met there; the change's own bar for rules about one kind of change
  was not)
- **Date:** 2026-12-07

## Context

ADR 0046 found two gaps left in P1.5 that neither word matching nor embedding
similarity closes:

1. **Rules about every change lost their slots** to rules about one kind of change. On
   the fourth set, "Docker image changes always pin the base image by digest" and
   "Always label data-warehouse model changes" took slots of `make check` and
   docstrings: 22 of 34 shown.
2. **Rules about a kind of change were missed** when the task did not use their words.
   An example is "Schema changes always come with a migration" for "make the phone
   number required", missed on two tasks of the fourth set.

## Decision

1. **A rule has a scope** (`domain/scope.py`):
   - **every change**: a rule about how the project is changed (no anchor, or anchored
     only to test setup, the changelog, build or CI files, as in ADR 0041) whose title
     names no kind of change;
   - **kinds of change**: the title names them;
   - **code**: everything else, ranked as before.

   The kinds are database, dependencies, API, user-facing text, user interface, mobile
   app, containers, CI, infrastructure and documentation. Each has a fixed list of
   general software-engineering words.
   - A rule about several kinds applies when a task involves all of them. "Strings in
     the iOS app are translated" is not for a website's text.
   - Words inside code names and paths are not read ("must not import depot.api",
     "api.py never runs SQL"). The development sets showed that these misread module
     rules as API rules.
   - A team can set the scope: `bitroot memory add --scope every|database|api|…`,
     stored as `scope:…` tags. These override the title.
2. **The kinds a task involves** come from:
   - its words: "required" and "store" mean database, "library" dependencies,
     "endpoint" API, "page", "email" or a language means user-facing text;
   - its three most central files: migrations, `api.py`, locales.
3. **The briefing**, after the ranked rules:
   - rules about every change, up to 6 (was 4 rules "about changes in general");
   - then rules about the kinds of change the task involves, up to 4, by score, with
     the reason "applies to database changes" and so on;
   - then the high-severity titles of ADR 0044.

   A rule about one kind of change no longer competes for the every-change slots.

## Results

The seventh held-out set (`scripts/recall_holdout7/`, boxoffice) was frozen before any
code for this change, with its bar written down. It was recorded once before the change
and once after; offline, no agent.

| Scale (297 rules) | Before | After | Bar |
|---|---|---|---|
| Rules about every change | 17 / 32 | **32 / 32** | 32/32: met |
| High-severity rules | 3 / 3 | 3 / 3 | 3/3: met |
| Target rule in the briefing | 5 / 8 | **7 / 8** | ≥ 7/8: met |
| Rules about one kind of change | 2 / 8 | 5 / 8 | ≥ 6/8: **not met** |
| All applicable rules shown | 31 / 57 | **49 / 57** | ≥ before: met |
| False positives / rules shown | 55 / 94 | 49 / 107 | none |
| Generated rules about other kinds shown | 15 | 5 | none |
| Median briefing | 1,910 chars | 2,066 chars | none |

| Small (40 rules) | Before | After |
|---|---|---|
| Rules about every change | 25 / 32 | 32 / 32 |
| Rules about one kind of change | 2 / 8 | 5 / 8 |
| Target rule in the briefing | 6 / 8 | 7 / 8 |
| All applicable rules shown | 39 / 57 | 49 / 57 |
| False positives / rules shown | 43 / 91 | 42 / 101 |

**P1.5's acceptance on this set is met:** every rule about every change in every task,
no high-severity rule dropped, and the target in 7 of 8 briefings at ~300 rules.

**The change's own bar for rules about one kind of change is not met** (5/8 against
6/8). The three misses have no cue in the task's words:

- the migration rule for "create discount codes … usable a limited number of times"
  (the target, so the one target miss) and for "hold the chosen seats for 10
  minutes". Both need new stored data, but say nothing about storing;
- the text rule for "ask buyers for their date of birth at checkout".

Also, rules about a kind of change can be shown where they do not apply:
- the migration rule for an email reminder, because a migration file was among the
  task's central files;
- the generated rules "Never change the marketing site's wording …" (user-facing text)
  and "Changes to the warehouse loader's schema …" (database), 5 times in all.

**Development sets** (the six earlier sets at scale; raw rows
`recall-holdout{,2,3,4,5,6}-scale-adr0047.jsonl`), against ADR 0044's rows:

| | ADR 0044 | ADR 0047 |
|---|---|---|
| Target rule in the briefing | 42 / 48 (8, 5, 7, 6, 8, 8) | **44 / 48** (8, 5, 7, 8, 8, 8) |
| All applicable rules shown | 149 / 209 | 163 / 209 |
| Rules about every change | 54 / 66 | 66 / 66 |
| High severity (fifth, sixth sets) | 14 / 14, 10 / 12 | 14 / 14, 10 / 12 |
| False positives / rules shown | 322 / 522 | 343 / 565 |

The fourth set's two misses were both the migration rule ("make the phone number
required", "rate the trainer"); both are now found. The second set is still 5/8: the
three misses there need an inference ("already live" means published) that this
change does not attempt.

The vocabulary was written after the seventh set's tasks had been written, by the same
author. It was checked against the development sets only. The seventh set was run
once, and its words were not added to any list: "discount", "hold", "checkout" and
"keep it with" are not cues.

## Consequences

- Rules that apply to every change now reach every briefing, within six. A project
  with more than six gets the first six by text match, then test setup, changelog,
  build, no anchor.
- Briefings are longer: the fourth set's median is 2,460 of the 2,500 characters.
  Rules that do not fit in full are given by title (ADR 0031). No briefing on any of
  the seven sets was shortened.
- "Inference" misses remain: a task that needs a database change but does not say so.
  The vocabulary cannot reach them, and ADR 0046 showed embeddings do not either.
- Rules with a subject outside the vocabulary are still read as every-change rules,
  for example "Always label data-warehouse model changes". A team can fix one with
  `--scope`.
- The seventh set is now a development set. P1.5's offline acceptance is met on one
  held-out set. The claim that matters, that BitRoot breaks no more rules than a rules
  file, still needs the new pre-registered agent comparison (ADR 0040, decision 4).
