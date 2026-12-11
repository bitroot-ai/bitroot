# ADR 0037: A real-repository pilot of team rules with and without BitRoot

- **Status:** Accepted (measurement; no product change)
- **Date:** 2026-12-05

## Context

The memory benchmark (ADR 0027–0031) uses a made-up shop with rules written for it.
The question the product has to answer is about real code: when a team's rules are
recorded in BitRoot, does a coding agent break fewer of them on real tasks? The owner
asked for that evaluation, on plane and on BitRoot itself, with Claude Code and Codex,
as a pilot of about $5.

## Decision

A pre-registered pilot (`scripts/real_eval/PILOT.md`, frozen in `29ef70b` before any
agent run):

- **Rules:** 10 per repository, drafted from conventions the code already follows and
  approved by the owner unchanged. **Tasks:** 4 per repository, each with the rules it
  is checked against (21 checks in all).
- **Conditions:** `none` (a fresh clone; AGENTS.md and the ADRs present, the rules not
  recorded anywhere) and `bitroot` (the same clone with the rules recorded as people's
  memories, the MCP server and the prompt hook). No hint about BitRoot in the prompt.
- **Agents:** Claude Code (Sonnet, file tools only, no shell) and Codex
  (`gpt-5.6-terra`, `workspace-write` sandbox with a shell).
- **Scoring:** fixed checks on the diff (`scripts/real_eval/checks.py`), each
  "followed", "broken" or "n/a". No model judges.
- Runner: `scripts/real_eval.py`. Raw results: `docs/benchmarks/real-pilot.jsonl`;
  every diff and transcript: `docs/benchmarks/real-pilot/`.

Measured before the runs: the first briefing contained 15 of the 21 checked rules.
The plane member-counts task got none of its three UI rules.

## Results (2026-12-05)

**Claude Code: all 16 runs completed** ($1.84 API-equivalent in total).

| Condition | Checks broken / checked | Input tokens, median per run | Total input tokens | Cost |
|---|---|---|---|---|
| none | **3 / 15** | 66,465 | 855,981 | $0.93 |
| bitroot | **1 / 15** | 88,084 | 1,008,620 | $0.91 |

Broken checks:

- **none:**
  - plane archive endpoint: the new `post` has no `@allow_permission`. It does set
    `permission_classes = [ProjectEntityPermission]`, an older plane pattern, so the
    endpoint is not open to everyone. It breaks the rule as written, not the intent.
  - plane member counts: hard-coded English in the UI.
  - BitRoot export-to-Markdown: the new command has no `--json` option.
- **bitroot:**
  - plane member counts: hard-coded English in the UI. This rule was not in the
    briefing (see above).

Of the 21 checks, 19 had the same verdict in both conditions (n/a included). On the
other 2, the `bitroot` run followed a rule the `none` run broke; never the reverse. BitRoot used more input tokens on 6 of 8 tasks
(+18% in total), at the same cost.

**Codex: stopped by the plan's usage limit after 4 runs.** The fourth (copy-link,
`bitroot`) failed with "You've hit your usage limit", resetting 2027-01-04. Only one
task has both conditions:

- **plane archive endpoint:**
  - `none` broke "views that change an issue record it with `issue_activity.delay`".
  - `bitroot` followed it. It also decorated its new action with `@allow_permission`,
    but the check scored that n/a: it only recognises handlers named
    get/post/put/patch/delete, and this one was a viewset action
    (`archive_completed_issues`).
  - `bitroot` used 1.22M input tokens against 0.89M.
- The other Codex rows are kept as they are, the failed one included, and are not
  counted.

**Deviations, recorded as they happened:**

- The plane "Copy link" task was badly chosen. The button already exists, so Claude
  correctly changed nothing in both conditions and all its checks are n/a.
- During the Codex runs, the MCP server's instructions were briefly edited in the
  working tree for ADR 0038 (05:55–05:58 UTC) and then reverted. Only the failed Codex
  copy-link `bitroot` run started in that window.

## Reading the results

- **This is a pilot.** 2 checks out of 15, from one run per cell, is not evidence of a
  real difference; a sign test on 2 discordant pairs cannot reach significance. It
  does show the setup works end to end on real repositories, for both agents, and the
  differences go in the direction BitRoot claims.
- Where BitRoot did not help, the rule had not reached the briefing. Retrieval is
  still the weak point (ADR 0035, 0036).
- The comparison is against an agent that was never told the rules. The claim BitRoot
  has to make is against the same rules written in a CLAUDE.md or AGENTS.md file. That
  condition is not in this pilot.
- Input tokens rose by about a fifth with BitRoot, as in ADR 0024, without a cost
  increase for Claude (caching).

## Consequences

- Next evaluation: more tasks (and better-checked ones: no task whose feature already
  exists), repeated runs, and a third condition with the rules in AGENTS.md/CLAUDE.md.
  Codex can continue after its quota resets, or with a paid plan.
- Check gaps found here: P2 should accept any decorated view method, not only the
  HTTP-verb names. Fix that before a full run, not retroactively for this one.
- Recall work continues (ADR 0036 follow-ups).
