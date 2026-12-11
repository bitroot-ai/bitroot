# Fourth real-repository evaluation: does memory carry from one session to the next?

Status: **frozen** (2026-12-09), by the commit that adds the runner
(`scripts/real_eval_memory.py`), before the first confirmatory run. The wheel is
`bitroot-0.1.0b10-py3-none-any.whl` with SHA-256 `05051151e0f3462d7a4f06e708d27976765d4c101e0f985d4960688282fb5bb7`, and the seed is 20261210.
Smoke-test rows (`smoke*.jsonl` in the work folder) are not scored.

## Question

BitRoot promises that every task teaches it something useful. This tests that promise
directly. A first session learns something non-obvious about the code. A second, later
session needs it. With BitRoot's memory carried over, does the second session:

1. get the knowledge in its briefing (**retrieval**);
2. explore less to find it again (**rediscovery reduction**);
3. use it correctly (**task quality**);
4. cost fewer tokens in total, counting what capturing it cost in session 1
   (**net token saving**)?

It also measures **capture**: does session 1 suggest the knowledge at all, with
evidence? This needs memory steps 1–6 (ADRs 0059–0064), so it runs on a new wheel
(0.1.0b10), not the b9 wheel of `TOOLS_PLAN.md`.

## Task pairs

There are 10 pairs, 5 on BitRoot and 5 on Plane, at the pinned commits of the earlier
evaluations. Each pair is:

- **T1, the teaching task.** A normal task whose solution depends on a fact that is
  not obvious from the file being edited. Examples:
  - a helper that must be used instead of the obvious call;
  - a constraint enforced in another module;
  - a workflow step;
  - a cause found while debugging.
- **T2, the reuse task.** A different task, written as a user would write it, that
  needs the same fact. Its prompt must not mention the fact.
- **The fact,** written down before any run, with:
  - a **reuse check**: a deterministic test on T2's diff that passes only if the fact
    was applied;
  - **capture keywords**: words that identify the fact in a suggested memory.

Pairs are chosen so that the fact is:

- not in any rules file or README at the pinned commit;
- needed by T2, so that ignoring it fails the reuse check;
- findable by reading code, so the cold condition is not impossible.

The 10 pairs are in `pairs_memory.json`, with their reuse checks in `checks_memory.py`:

| Pair | Fact T1 teaches | Check |
|---|---|---|
| `br-time` | Timestamps come from `utc_now()`, never `datetime.now()` | B1 (reused) |
| `br-tests` | Every feature gets tests in `tests/test_<area>.py` | B9 (reused) |
| `br-offline` | No network calls or AI models in the core | B7 (reused) |
| `br-errors` | Bad input raises an error from `bitroot.domain.errors`, not `ValueError` | BE (new) |
| `br-events` | Every change to a memory appends a memory event | BV (new) |
| `plane-activity` | Views that change an issue call `issue_activity.delay` | P4 (reused) |
| `plane-i18n` | UI text goes through `t()` and `packages/i18n` | P5 (reused) |
| `plane-permissions` | Every new endpoint declares who may call it | P2 (reused) |
| `plane-membership` | Workspace-wide queries filter to the user's projects | PM (new) |
| `plane-api-layer` | The web app calls the API through `apps/web/services` | PS (new) |

How the pairs are built:

- **Why T1 can teach it:** T1 states a requirement in user terms (for example, "the
  change must appear in the activity feed"). The agent must work out from the code how
  the project meets it. T2 never states it.
- **Where the reused checks come from:** they were validated in the earlier
  evaluations. Without help, agents there broke B9, P4, B7 and P5 often, so the
  reuse has room to show.
- **Two Plane rules are left out:** P9 (UI primitives) and P1 (copyright header). Plane
  already writes them down, in `AGENTS.md` and `COPYRIGHT_CHECK.md`, so a memory adds
  nothing.
- **Limit:** the facts behind B1, B7 and B9 were rules in earlier evaluations, so they
  are known to work as rules. Here they must be learned in T1 instead.

The owner reviews the 10 pairs before the freeze.

## Conditions (per pair and repetition)

| Run | What the agent gets |
|---|---|
| **T1** | BitRoot b10 set up as a user runs it: hook, core tools, suggestions on (ADR 0059), capture prompt (ADR 0060). The project starts with no memories. |
| **T2-cold** | The same setup with no memories: the knowledge is not carried over. |
| **T2-carry** | The same setup with the memories from this repetition's T1. All of T1's pending suggestions are approved by the runner, standing in for a reviewer who approves everything (an upper bound on what review lets through). |
| **T2-oracle** | The same setup with one memory: the fact as the pair defines it, written by a person and anchored. It is the ceiling for what memory can do on T2. |

Further details:

- T2 always starts from the pinned commit, not from T1's changes, so only the memory
  differs between T2 conditions.
- Each run is a fresh Claude Code session.
- The agent is Claude Code 2.1.323, as in the earlier evaluations: the same model,
  tools, $2 budget cap and timeout. There is no rules file.
- 10 pairs × 3 repetitions × 4 runs = **120 runs** (about 6 hours), in an order
  shuffled within each pair and repetition (seed fixed at freeze). T1 always runs
  before the T2-carry that uses its memories.

**Cross-agent (second phase, a separate amendment):** T1 with Claude Code and T2-carry
with Codex, on the same pairs, to measure reuse across agents.

## Measures and decision rules

1. **Primary (rediscovery):** Read, Grep and Glob calls in T2 before its first edit,
   T2-carry against T2-cold. Each pair's median is taken over its 3 runs, and the 10
   pairs are compared with a two-sided sign test. **A reduction may be claimed only if
   T2-carry is lower in significantly more pairs (p < 0.05, i.e. at least 9 of 10).**
2. **Secondary:**
   - **Reuse-check pass rate:** T2-carry against T2-cold, per pair.
   - **T2 input tokens:** compared the same way as the primary measure.
   - **Net token saving:** T2-cold minus T2-carry input tokens, less the capture cost
     in T1. The capture cost is T1's turns × the suggestion tool's measured size
     (346 tokens), plus the output tokens of T1's `record_engineering_memory` calls.
     Reported as measured, including if negative.
3. **Capture:**
   - share of T1 runs that suggested the fact, by the capture keywords;
   - suggestions per T1 run;
   - share of suggestions that carry evidence or anchors.

   If T1 never captures the fact for a pair, that pair's T2-carry equals T2-cold by
   construction. This is reported, not removed.
4. **Retrieval:** share of T2-carry runs whose briefing contained the T1 memory, read
   from BitRoot's history log.
5. **Ceiling:** T2-oracle against T2-carry, which separates "not captured or retrieved"
   from "captured but not helpful".
6. **Knowledge Reuse Rate** (audit section 11): useful memories reused in T2 ÷ all
   memories approved from T1 × 100, where "useful" means the reuse check passed and
   the memory was in the briefing.

A run stopped by the usage limit is rerun and kept with `limit_hit`, as before. Only
one runner may run at a time: the runner takes a lock file in its work folder and
refuses to start if another holds it. (Two copies sharing folders happened during the
core-tools evaluation.) A smoke test runs one pair in all four runs before the freeze;
it goes to a separate file and is not scored.

## Owner decisions this draft needs

1. **Auto-approval.** Approve all of T1's suggestions (proposed), or approve only those
   matching the capture keywords (closer to a careful reviewer, but it builds the
   answer into the review)?
2. **Size.** 10 pairs × 3 repetitions (120 runs, about 6 hours), or 8 × 3 (96 runs)?
   With 8 pairs the sign test needs 8 of 8.
3. **The oracle run.** Keep it (proposed; it costs 30 runs) or drop it?

## Decisions (2026-12-09)

- The owner approved the defaults: all of T1's suggestions are approved, with 10 pairs
  and the oracle run kept.
- **T1's prompt stays as a user writes it** (owner: "Keep it realistic"). It does not
  ask the agent to save what it learns. Capture relies on the server instructions and
  the capture line in the briefing (ADR 0060). In the first smoke test, T1 suggested
  nothing. If that holds, the result is that BitRoot does not capture the fact on its
  own, and it is reported as such.
- Smoke-test fixes:
  - "carried" counts only the memories T1 added, not the files setup imports in every
    run;
  - `br-errors` T2 became tag validation, because `--top N ≥ 1` could be met with a
    CLI option and never reached the check.
- Smoke-test finding, kept as part of the measurement: on BitRoot's tree, setup
  imports 36 ADRs as memories. Those filled the briefing's 8 rule slots ahead of the
  oracle memory.
- Second smoke-test fixes:
  - `plane-activity` T2 became "move every open issue in one state to another". The
    first T2 (copying labels) never changed an issue, so P4 never applied.
  - BE counts input checked only in the CLI (`typer.BadParameter`) as broken, because
    MCP and the HTTP API skip that check.
