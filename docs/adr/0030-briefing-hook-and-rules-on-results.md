# ADR 0030: Brief the agent without being asked

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

Two benchmarks showed the same failure. Agents that may call BitRoot mostly do not:
in the memory benchmark (ADR 0027) they called it in 2 of 16 runs and broke 6 of 10
hidden team rules, while the same rules in `CLAUDE.md`, or a briefing the agent was
told to fetch, prevented every break. ADR 0027 proposed two changes: deliver the
briefing without relying on the agent to ask, and attach anchored rules to every tool
result that names a file.

## Decision

- **`bitroot hook`** is a Claude Code `UserPromptSubmit` hook. Claude Code passes the
  prompt as JSON on stdin; what the hook prints is added to the agent's context.
  - The first real prompt of a session gets a briefing (`brief` with at most 6 code
    pointers, 8 memories and 4 related items, capped at 6,000 characters; made
    smaller later, see Results): pointers
    to code the agent can read, and the team rules that apply, fresh ones only.
  - Later prompts in the same session get only rules not given yet, so follow-ups
    cost almost nothing. Which rules a session has seen is kept in
    `BITROOT_HOME/hook-sessions/` (keyed by a hash of the session id, pruned after
    7 days).
  - Commands (`/…`, `!…`, `#…`) and prompts under three words get nothing.
  - Outside a registered BitRoot project, with `BITROOT_HOOK=off`, or on any error, it
    prints nothing and exits 0; errors go to `BITROOT_HOME/hook.log`. It can never
    block a prompt.
  - Briefings are recorded in the context history with interface `hook` (migration
    0012 rebuilds `context_queries` to allow it, keeping every row).
- **Installing it** (`bitroot hook install`, or `bitroot setup` / `bitroot claude`
  with the Claude agent; `--no-hook` skips it) writes Claude Code's *user* settings
  (`~/.claude/settings.json`, or `$CLAUDE_CONFIG_DIR`), because a hook in project
  settings would mean writing into the repository. It shows what it will do and asks
  first; without a terminal it only says how. It keeps other settings and hooks,
  writes atomically, keeps the previous file as `settings.json.bitroot-backup`,
  replaces only its own entry (so a moved `bitroot` is updated, not duplicated), and
  refuses to touch a settings file it cannot parse. `bitroot hook uninstall` removes
  only its own entry.
- **MCP results that name files end with the rules anchored to them**
  (`get_file_outline`, `get_file_history`, `list_http_routes`, `search_code`,
  `get_relationships`): at most 5 per result, each rule once per server session, and
  not repeated if a `retrieve_context` briefing already gave it. The server
  instructions tell the agent to follow them.
- Hook and installer live in `interfaces/cli/hook.py`; the Core gains only
  `MemoryService.anchored_to_paths` and the `hook` interface value.

## Results

Memory benchmark (ADR 0027 method, same fixture, model and 16 runs per condition; the
hook condition also has the MCP server with the optional-use hint):

| condition | target rule broken | median cost | median input tokens | BitRoot calls |
|---|---|---|---|---|
| none | 7/16 | $0.034 | 30.6k | 0 |
| claude_md | 0/16 | $0.040 | 37.9k | 0 |
| bitroot (optional) | 6/16 | $0.037 | 41.5k | 2 |
| forced | 0/16 | $0.043 | 45.7k | 16 |
| **hook** | **0/16** | $0.043 | 36.6k | 0 |

- The briefing reached the agent in 16 of 16 runs (checked from Claude Code's hook
  events) and every rule was kept, as with `CLAUDE.md` and the forced briefing.
- It needed no tool call: median input tokens were lower than with the forced
  briefing (36.6k against 45.7k) and close to `CLAUDE.md`; median cost was about the
  same as forced and 7% above `CLAUDE.md`.
- Rules on MCP results were not exercised: with the hook, agents made no BitRoot
  calls. They are covered by unit tests only.

Agent benchmark (ADR 0024 method: 18 past commits, paired against the same baseline
runs; totals over the 18 tasks, as in ADR 0026):

| condition | cost | input tokens | turns | BitRoot calls (runs using it) | edited a file the commit changed |
|---|---|---|---|---|---|
| baseline | — | — | — | — | 16/18 |
| bitroot (optional) | −10% | +17% | −11% | 3/18 | 16/18 |
| forced | 0% | +33% | −10% | 18/18 | 16/18 |
| **hook** | +4% | +33% | −9% | 0/18 | 17/18 |

- Cost did not change: the hook run was cheaper on 8 of 18 tasks and the median
  paired ratio was 1.01. The briefing costs as many input tokens as a forced
  `retrieve_context` call, and agents took fewer turns and tool calls (median 9.5
  turns against 12) without that saving showing in cost.
- So the hook makes BitRoot's rules reach the agent every time at no measured change
  in cost, but it does not save tokens. A smaller first briefing is the next lever.

### Smaller first briefing (measured 2026-12-05)

Because the first briefing is resent with every turn, it was cut down (commit
`6c0ef4d`). It now holds the rules and code pointers only, at most 5 pointers,
no related items, and a 2,500-character cap. ADR 0031 later budgeted that cap so
code pointers are always kept. The size reaching agents in the memory benchmark
fell from a median of 4,087 characters to 1,896. `hook_only` is the same briefing
with no MCP server, so no tool definitions.

Memory benchmark (20 rules, 16 runs each; `mb-compact` work directory):

| condition | target rule broken | median cost | median input tokens |
|---|---|---|---|
| claude_md | 0/16 | $0.040 | 37.9k |
| hook (full briefing, above) | 0/16 | $0.043 | 36.6k |
| hook (smaller briefing) | 0/16 | $0.039 | 39.4k |
| hook_only (smaller, no MCP server) | 0/15 (1 run errored) | $0.039 | 34.7k |

Agent benchmark (18 past commits, totals against the same baseline runs;
`bench-compact` work directory):

| condition | cost | input tokens | turns | cheaper than baseline | median paired cost ratio | edited a file the commit changed |
|---|---|---|---|---|---|---|
| hook (full briefing, above) | +4% | +33% | −9% | 8/18 | 1.01 | 17/18 |
| hook (smaller briefing) | −6% | +23% | −10% | 14/18 | 0.92 | 18/18 |
| hook_only (smaller briefing) | −3% | +2% | −8% | 12/18 | 0.92 | 17/18 |

- **Measured:** the smaller briefing kept every rule in the memory benchmark and
  moved the agent benchmark from about no change in cost to slightly cheaper.
  Without the MCP server's tool definitions, input tokens were about the same as
  without BitRoot.
- **Not shown:** that these differences are real rather than run-to-run noise.
  It is one run per task. The baseline, bitroot and forced rows are the earlier
  runs, reused. 11 of the 36 runs (10 Plane tasks, 1 other) stopped on the
  account's usage limit and were run again later the same day. Earlier
  repeat runs moved per-task cost by ±20% (ADR 0027).
- In neither benchmark did agents call BitRoot's MCP tools when they had the
  briefing (0/18 runs).

## Consequences

- With the hook, BitRoot matches `CLAUDE.md` on this benchmark without the team
  maintaining a rules file. It still does not beat it here; where it could (hundreds
  of rules, recorded rather than written rules, rules that go stale) remains untested.
- Every prompt in a BitRoot project now starts a `bitroot` process (about the cost of
  one briefing); prompts outside projects pay only the start-up and a lookup.
- Results come from one model, one small codebase and two repetitions per cell.
