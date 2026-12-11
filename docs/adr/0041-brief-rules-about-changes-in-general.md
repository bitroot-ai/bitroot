# ADR 0041: Brief rules about changes in general after the ranked rules

- **Status:** Accepted (measured on a fourth held-out set, frozen in `9be3779`)
- **Date:** 2026-12-07

## Context

In the full real-code evaluation (ADR 0040), 41 of the 50 checks broken only with
BitRoot were B9, "every feature gets tests". B9 reached the briefing in 3 of 48 runs.
It is anchored to `tests/conftest.py`, a file no task touches, and it shares few words
with any task, so it was almost never a candidate. Agents called the MCP server 3 times
in 96 runs, so a rule missing from the first briefing stayed missing.

Rules like this ("always run `make check`", "every change gets a changelog entry",
"public functions have docstrings") are about changes in general. They apply to every
task in their scope, whatever it touches, and ranking by text and anchor will not find
them.

A fourth held-out recall set (`scripts/recall_holdout4/`, gymbook) was written and
frozen before this change. Its README pre-registered the measure and the bar. It has
six process rules among 38, and 8 generated general rules among the 294 at scale that
apply to parts of the company the tasks never touch.

## Decision

A **process rule** is a convention, constraint or instruction that either has no
anchor, or is anchored only to test setup (`conftest.py`, pytest/jest/vitest/playwright
config), a changelog, or build and CI files (Makefile, `pyproject.toml`,
`package.json`, Dockerfile, pre-commit, CONTRIBUTING, CODEOWNERS, CI workflows)
(`domain/search.py` `process_rank`).

After the ranked rules, the briefing appends up to `PROCESS_SLOTS = 4` process rules
not already chosen, never more than half the memory limit. They are ordered by:

1. text match with the task;
2. class: test setup, then changelog, then build/CI, then unanchored;
3. title.

Each is shown with the reason "applies to changes in general". The ranked rules are
unchanged; this only adds rules after them. With a memory limit of 1, nothing is added.

Migrations are not a process rule: a rule anchored to `migrations/` applies to schema
changes, not to every change, and stays with the ranked rules.

## Results

Recorded once before the change (`9be3779`) and once after (`f957c01`); offline, no
agent. Raw rows: `docs/benchmarks/recall-holdout4-{small,scale}{-baseline,}.jsonl`.

| Scale (294 rules) | Before | After |
|---|---|---|
| Process-rule recall (primary) | 1 / 34 | **22 / 34** |
| `p-tests` shown | 0 / 8 | **7 / 8** |
| Target rule in the briefing | 3 / 8 | 6 / 8 |
| All applicable rules shown | 14 / 54 | 35 / 54 |
| False positives / rules shown | 44 / 64 | 54 / 96 |
| Median briefing | 1,404 chars | 2,015 chars |

| Small (38 rules) | Before | After |
|---|---|---|
| Process-rule recall | 2 / 34 | 28 / 34 |
| `p-tests` shown | 0 / 8 | 7 / 8 |
| Target rule in the briefing | 2 / 8 | 5 / 8 |
| All applicable rules shown | 15 / 54 | 41 / 54 |
| False positives / rules shown | 42 / 64 | 42 / 96 |

**All three pre-registered bars are met at scale:** `p-tests` in at least 7/8 tasks
(7/8), process-rule recall at least 17/34 (22/34), and target hits no lower than
before (6/8 against 3/8).

What it does not do:

- **The M1 recall target (7/8) is still not met** on this set: 6/8 at scale, 5/8 at
  38 rules. The roadmap's P1.5 acceptance, "every always-apply rule in the briefing of
  every task it covers", is not met either (22/34).
- In `phone-required`, the task that also needs `p-migration`, `p-tests`,
  `p-changelog` and `p-check` were all missed.
- At scale, the generated general rules for other parts of the company compete for
  the four slots. `g-general-7` (Docker) is the most frequent new false positive. A
  rule's scope (which part of the repository it governs) is not known to the ranking.
- Briefings are longer (median +611 characters) and carry more rules that do not apply
  (54 of 96 shown at scale).

**Regression checks** on the three earlier sets at scale (development sets, recorded
afterwards in `recall-holdout{,2,3}-scale-adr0041.jsonl`):

- First set: target 8/8 (6/8 when recorded at ADR 0035; part of the gain is ADR 0039).
- Second set: 5/8, unchanged.
- Third set: 7/8, unchanged.

No task lost its target rule.

## Consequences

- The kind of rule behind most of ADR 0040's gap now reaches the first briefing in
  7 of 8 held-out tasks. Whether agents then follow it is not measured here; that needs
  a new pre-registered agent evaluation with new tasks, never the 16 of ADR 0040.
- Still open in P1.5:
  - caps and truncation must not drop high-severity rules (needs a severity signal);
  - rules need a scope, so that general rules for another part of the repository do
    not take the slots;
  - precision.
- The fourth set is now a development set, like the first three.
