# Next milestones

Audit of 2026-12-04. Based on IMPLEMENTATION_STATUS, TECHNICAL_DEBT,
CODEX_INTEGRATION_PLAN and PRODUCT_GAPS.

## Where BitRoot stands

Brief phases 1–8 are built, tested (325 tests, 94% coverage) and exercised on real
repositories; phase 9 is partly built (API, CLI, browser UI; no desktop app). The
measured value is narrow: with the automatic briefing, agents keep team rules as well as
with a CLAUDE.md file, at no change in cost. BitRoot does not yet beat a rules file, and
its memory retrieval breaks down at 300 rules. Codex, the next milestone the product
owner named, is not connected.

## Recommended next milestone: M1, "Memory that scales, shared by two agents"

One milestone, because the two goals depend on each other. Sharing memory between Claude
Code and Codex is only worth it if the right memory reaches each agent, and the
scale problem (R1) is where retrieval fails today.

Exit criteria (all measured, none assumed):

1. With 300 rules, the needed rule is in the first briefing for at least 7/8 tasks
   (`memory_bench.py recall --variant scale`; 4/8 at the audit, 6/8 after ADR 0031), with no
   loss at 20 rules (8/8), **and at least 7/8 on a held-out set not used for tuning**.
   First held-out run (ADR 0035): 6/8 at 38 and 294 rules, with 39 of 64 rules shown not
   applying, so this criterion is not met. After concern matching (ADR 0036) the second held-out
   set scored 5/8 at both sizes, still not met. A third held-out set (ADR 0039) scored 7/8 at
   both sizes, so the criterion is met on one of three sets; the ranking before ADR 0039 also
   scored 7/8 there, and about 63% of rules shown still do not apply.
2. Agent runs on the 300-rule project: BitRoot with the hook breaks no more rules than a
   300-rule CLAUDE.md, at lower input tokens (the claim BitRoot needs to make).
   Real-repository pilot (ADR 0037): Claude broke 1 of 15 checked rules with BitRoot and
   3 of 15 with no rules given, at +18% input tokens.
   On the synthetic 300-rule project (ADR 0031, `memory-mb-scale.jsonl`, 8 tasks × 2) the
   targeted rule was broken in 0/16 runs with a 300-rule CLAUDE.md and 0/16 with the hook
   (any checked rule: 0/16 and 1/16), at median input tokens of 93.0k and 33.1k. The
   real-repository comparison (ADR 0040, 240 pre-registered runs) **did not support the
   claim: not met.** At ~300 rules BitRoot broke 31/138 checks against 4/144 with a
   rules file (upper bound +25.0 points, limit +5); at 10 rules 27/138 against 5/142.
   Next: rules that apply to every change reach the briefing, caps stop dropping
   high-severity rules, measured on a new held-out set (ADR 0040, decision 4).
   First step done (ADR 0041): on a fourth held-out set the tests rule now reaches 7/8
   briefings (was 0/8) and target recall is 6/8 at ~300 rules (was 3/8). Severity
   (ADR 0043, 0044) and rule scope (ADR 0047) followed: on a seventh held-out set at 297
   rules every rule about every change reached every briefing (32/32), no high-severity
   rule was dropped (3/3) and the target was in 7/8. Embeddings did not help (ADR 0046).
   **The new pre-registered comparison (ADR 0050, 288 runs, rules imported by
   `bitroot setup`, 0.1.0b3) met this criterion for Claude Code.** At ~300 rules BitRoot
   broke 12/166 checks against 14/169 with the rules file (upper bound +1.3 points,
   limit +5), at 46% fewer median input tokens. At 10 rules it was not shown (upper
   bound +6.0).
3. Codex is connected by `bitroot setup`, asks first like Claude Code, and reads the same
   store; a memory recorded through one agent is retrieved through the other
   (automated test, then a scripted real run).
4. No regressions: full test suite, code-search recall on Plane and the four private
   repositories (ADR 0025 numbers), MCP tool-definition size.

### Five highest-priority engineering tasks

| # | Task | Why first | Where |
|---|---|---|---|
| 1 | **Fix memory ranking for briefings.** Drop generic coding words and path fragments from memory matching; rank memories anchored to the relevant code and to modules it imports alongside text matches; stop filling slots with weak matches | Highest-risk debt (R1); BitRoot's only measured advantage | `services/search.py` `context()`; measure with `memory_bench.py recall`, then agents on the scale variant |
| 2 | **Make benchmark failures diagnosable and find the transient index failure** | Two unexplained `bitroot index` exits (R2) | `scripts/agent_bench.py`, `scripts/memory_bench.py`: log stderr; reproduce under concurrent load |
| 3 | **Agent adapters, and the briefing split from Claude Code's format** | Prerequisite for Codex without growing conditionals | `interfaces/cli/setup.py`, `interfaces/cli/hook.py` (A4, A5) |
| 4 | **Codex connection: project from MCP roots or working directory, setup adapter, opt-in writes** | The named next milestone | `interfaces/mcp/server.py`, `interfaces/cli/setup.py` (CODEX_INTEGRATION_PLAN steps 2–3) |
| 5 | **Protect recorded knowledge: back up before migrations, memory export/import** | Hand-recorded memory is the one thing that cannot be rebuilt from the repository (R3, R4) | `storage/database.py`; new CLI and API commands |

### Not in M1

- Desktop app (brief: after the Core and developer workflows are proven).
- New languages, new MCP tools, code-search tuning (code search is measured and stable;
  "do not touch" list in TECHNICAL_DEBT).
- Browser UI work beyond what M1 needs (agents tab showing both agents and a review queue
  for agent-recorded memories). The other UI gaps go to M2.

## M2 candidates (after M1, in order)

1. **Rule capture.** Import rules from review comments on merged pull requests and
   commit messages; let an agent propose a rule when corrected, for a person to verify in
   the UI. Rules are hard to get in today, and memory's value depends on them.
2. **Browser UI completion.** Doctor view, briefing history and quality, agent sessions,
   dependency path, supersede, a relationship graph; remove and rename projects.
3. **Scale and accuracy evidence.** Index and briefing latency on 20k and 100k files;
   labelled precision and recall for relationships (R5, R6).
4. **Distribution.** PyPI package, Windows support; public source if the product owner
   decides so.
5. **Desktop app** (Tauri, wrapping the browser UI), once the workflow is proven.

## Decisions needed from the product owner

- ~~May agents record memories by default?~~ Decided in the execution plan: agents
  suggest, people approve by default, configurable per project and kind (ADR 0034).
- Which Codex surface first: the CLI or the desktop app?
- Is the 300-rule benchmark the claim to aim for, or should real repositories with real
  rule sets replace it (needs a team willing to share rules)?
