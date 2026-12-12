# Token efficiency: audit, measurements and plan

Date: 2026-12-09, against `main` at 0.1.0b9 (unreleased). This is a proposal: nothing
here is implemented beyond ADR 0057, which is being measured now
(`scripts/real_eval/TOOLS_PLAN.md`).

Every number below is labelled either **measured** (it comes from a recorded run or
file in this repository) or **hypothesis**.

## 1. Current-state audit

How context reaches an agent today:

| Path | What | Where | Cost profile |
|---|---|---|---|
| Briefing hook | On the first real prompt of a session: up to 5 code pointers (`path:line symbol`) and up to 8 rules, capped at 2,500 characters. Later prompts get only rules not yet given in the session. Prompts that are commands or a couple of words get nothing | `interfaces/briefing.py` (ADR 0030, 0031); adapters in `interfaces/cli/hook.py` for Claude Code, Codex, Gemini CLI, Copilot CLI and Cursor | Added once, then **resent with every turn** as part of the conversation |
| MCP server | Read tools; results that name files end with the rules anchored to them, each rule shown once per server session | `interfaces/mcp/server.py` (ADR 0010, 0026, 0030, 0057) | Tool definitions **resent every turn**; results only when called |
| Server instructions | 830 characters telling the agent when to call `retrieve_context` | `INSTRUCTIONS` in the same file | Every turn |
| Retrieval | Ranking of code and memories for a task: text, anchors, relationships, recency and severity | `services/search.py`, `services/memory.py` (ADR 0007, 0031, 0039, 0041, 0043, 0044, 0047) | Runs locally; costs no agent tokens |
| Freshness | The index refreshes before each briefing. Rules whose anchored code changed are marked `needs_review`. Briefings follow edited and deleted code without a reindex | `core.refresh_before_reading`, ADR 0016, 0032; `test_briefings_follow_edited_and_deleted_code_without_reindexing` | Already exists |
| Deduplication | Rules once per agent session (hook) and once per MCP session (results). Possible contradictions named, at most 3 pairs. Duplicate memories are detected on import | `briefing.py` state, `_rules_note`, `possible_contradictions` (ADR 0016) | Already exists |
| Token accounting | Per-run input, cached and first-turn tokens, cost, turns, tool calls, briefing size and rules received, from Claude Code's stream-json | `scripts/real_eval*.py`, `docs/benchmarks/*.jsonl` | Claude Code only. **No Codex run with BitRoot has token data** |

Capabilities to reuse rather than rebuild: the index and its relationships,
change-impact analysis, anchored memories with provenance, the per-session rule
state, the evaluation runners, `bitroot report`, and context ratings
(`rate_context`).

## 2. Token-consumption analysis

These are the 10-rule cells of the pre-registered evaluation
(`docs/benchmarks/real-import.jsonl`, 48 runs per cell, Claude Code 2.1.323). All
values are medians and all are **measured**.

| Condition | Input tokens | First turn | Turns | Output | Read+Grep+Glob before first edit | Rules broken |
|---|---|---|---|---|---|---|
| none | 104k | 7.2k | 14 | 3.5k | 7 | 25.9% |
| rules file | 162k | 8.2k | 18.5 | 5.1k | 9 | 6.0% |
| BitRoot (0.1.0b3) | 147k | 10.7k | 17 | 4.5k | 8 | 8.5% |

Measured on the current code: the fixed context BitRoot adds to every turn is about
2,860 tokens:

- 11 tool definitions: about 1,650 tokens; with `--all-projects`, 12 tools and about
  2,060 tokens;
- the briefing: about 600 tokens;
- the server instructions: about 200 tokens.

Most of these input tokens are cache reads, so cost rose less than tokens did (ADR 0024).

Where BitRoot's extra 43k tokens over `none` come from:

- **Fixed context resent on every turn.** About 3.5k per turn over about 17 turns is
  roughly 60k cumulative input, most of it cached. This is an estimate from the
  measured parts.
- **More turns** (17 against 14). This is the agent doing what the rules ask, such as
  tests and activity records. The rules file causes the same and more (18.5 turns), so
  it is the cost of following rules, not waste.

## 3. Identified inefficiencies

1. **Code pointers are mostly unused (measured).** In the 48 BitRoot runs at 10 rules,
   the briefing named 207 files. The agent:
   - read 34 of them (16%);
   - edited 24 of them, which is 12% of the pointers;
   - edited 194 files in all, so the briefing named only 24 of them (12%).

   About half of each briefing is resent every turn and rarely used.
2. **BitRoot does not reduce exploration (measured).** Read, Grep and Glob calls before
   the first edit had a median of 8 with BitRoot against 7 with no rules, and 9 with
   the rules file. The hypothesis that the index replaces exploration is not supported
   on these tasks.
3. **Tool definitions are resent and rarely used (measured).** Claude Code called
   BitRoot's tools 3 times in 144 runs, yet the definitions are the largest fixed cost.
   ADR 0057 addresses this, and its evaluation is running.
4. **Rules are duplicated when the agent loads the same file (measured).** With
   `CLAUDE.md` loaded and BitRoot both on, input was 349k against 316k at ~300 rules,
   about 10% more. This is what a user gets by default after `bitroot setup`, which
   leaves `CLAUDE.md` in place. It did break the fewest rules (5.4%).
5. **No exploration or rediscovery is measured across sessions (gap).** Every task is
   one fresh session. The value most likely to save tokens, not rediscovering a
   decision or a convention found in an earlier session, has never been measured.
6. **No Codex token data with BitRoot (gap).**

## 4. Baseline benchmarking methodology

The existing methodology is sound and is reused:

- pinned agent build, model, tools, budget and timeout;
- clones at fixed commits;
- shuffled cell order;
- three repetitions per cell;
- pre-registered decision rules;
- runs stopped by the usage limit kept in the file and rerun.

Additions proposed:

- **Net token savings** = (baseline total − BitRoot total) / baseline total, as the
  brief defines it. Totals per category: uncached input, cache creation, cache read and
  output, plus cost. BitRoot's overhead is already inside these totals, because the
  hook output and the tool definitions are part of the agent's input.
- **Quality gate first.** A saving counts only on runs that complete the task and have
  no more rules broken than the baseline. Report the saving overall and on matched-
  quality runs.
- **Exploration tokens:** the size of tool results from Read, Grep, Glob and Bash
  before the first edit, from the transcript.
- **Briefing tokens:** the hook output size, multiplied by the turns it is resent in.
- **Redundancy:** the share of briefed rules whose text the agent already had (for
  example from a `CLAUDE.md` it loaded).
- **Retries:** the agent rerunning the same tool with the same arguments, and turns
  after a failed test.
- **Multi-session tasks (new):** two or three dependent tasks on the same repository,
  in sequence, where a later task needs a decision or finding from an earlier one.
  These are compared with and without BitRoot memory carried between sessions. This is
  the scenario BitRoot is meant for and the one never measured.
- **Codex:** the same tasks, once the Codex evaluation runs (scheduled from
  2027-01-04).

## 5. Proposed metric: Engineering Context Efficiency (ECE)

ECE is a set of components reported side by side, not a single score. Each component
answers a different question, and combining them would hide trade-offs; for example, a
shorter briefing can raise precision while losing a rule that mattered.

| Component | Definition | Source |
|---|---|---|
| Rule recall | Checked rules that apply to the task and were in the briefing / checked rules that apply | `diagnose.py`, existing |
| Rule precision | Briefed rules that apply to the task / briefed rules | Needs per-task applicability, which the checks already give |
| Pointer precision | Briefed code pointers the agent read or edited / pointers. Today: 16% read, 12% edited | Transcripts; computed above |
| Pointer recall | Edited files the briefing named / edited files. Today: 12% | Transcripts |
| Exploration before first edit | Read, Grep and Glob calls, and their result tokens | Transcripts |
| Context tokens per turn | Fixed tokens BitRoot adds per turn (tools, instructions, briefing) | `tools/list`, hook output |
| Outcome-adjusted tokens | Total input tokens per task completed with no checked rule broken | Runs |

**Limitations:**

- Precision and recall depend on the checks and tasks chosen.
- "The agent read the file" is a proxy for useful, not proof.
- Outcome-adjusted tokens mix quality and cost on purpose, but they say nothing about
  rules that were not checked.
- Comparisons hold only within one agent build and one model.

The one combined number worth reporting is **outcome-adjusted tokens**, always next to
its parts.

## 6. Ranked optimization opportunities

| # | Change | Expected saving | Complexity | Risk to correctness | Measurable now |
|---|---|---|---|---|---|
| 1 | Core tool set (ADR 0057), already built | About 900 tokens per turn for briefed agents (estimate). Being measured | Done | Low: tools were almost never called | Yes, running |
| 2 | Send code pointers only above a confidence threshold, or as one line | Up to about 300 tokens per turn (hypothesis: about half the briefing) | Small | Low: pointers were read 16% of the time | Yes: rerun the token evaluation, plus pointer precision |
| 3 | Improve pointer retrieval (use the relationships and change-impact paths the index has, not only text) | Could make the pointers worth their tokens and cut exploration (hypothesis) | Medium | Low | Offline first: pointer recall against the files agents edited, on recorded runs |
| 4 | Skip rules the agent already loads (rules from `CLAUDE.md` when Claude Code loads it) | About 10% at ~300 rules (from 349k against 316k) | Small | **Medium:** the `both` cell broke the fewest rules, so repetition may help | Yes, but needs a rule-breaking check, not only tokens |
| 5 | Multi-session memory benchmark | None directly; it measures the main untested benefit | Medium | None | New evaluation |
| 6 | Trim the server instructions for briefed agents | About 100 tokens per turn | Trivial | Low | Folded into #1's measurement |

Not proposed: compression, caching layers, embeddings for ranking (ADR 0046 found no
gain), and new infrastructure. Nothing measured justifies them.

## 7. Recommended implementation sequence

1. Finish the ADR 0057 evaluation. Release 0.1.0b9 only if its pre-registered rule
   holds, or as a neutral change if it does not.
2. **#2, pointer threshold:** measure pointer precision offline on the recorded runs
   first, then run the same three-condition token evaluation.
3. **#3, better pointers:** offline, against the files agents actually edited in the
   recorded transcripts. Ship only if recall rises without more briefing characters.
4. **#5, multi-session evaluation:** pre-registered, Claude Code first, Codex once its
   evaluation starts.
5. **#4, only if #5 or a dedicated run** shows rule-following holds without the
   repetition.

## 8. Risks and trade-offs

- **Fewer tokens can mean more rules broken.** Every change is gated on the checked-
  rule rate, not on tokens alone.
- **The evaluation tasks are small,** about 40 seconds and 3 to 4 files. Exploration
  savings may only appear on larger tasks, so results here may understate or overstate
  real use.
- **The tasks are no longer held out** for rule-following. New tasks are needed for
  any rule-following claim.
- **Agents change:** Claude Code's tool search may defer MCP tool definitions in later
  builds, which would shrink #1's saving to nothing.
- **Claims:** until a measured net saving exists for a given setup, the site keeps
  claiming only ADR 0050's result: about half the input tokens of a ~300-rule rules
  file.

## 9. Phase 2: what testers can do now

These don't distract from validation:

- **With and without, simply:** a tester runs the same small task twice in the same
  agent, once with `BITROOT_HOOK=off` set and once without. They then compare the token
  and cost line their agent shows (`/cost` in Claude Code) and whether it followed
  their rules. This needs no new feature; add two lines to the tester page and an
  optional field on the quick form.
- **Most useful tester signal:** whether the briefing named the right files and the
  right rules. The quick form can ask "Did the briefing point at the right code?"
  (yes / partly / no), which feeds opportunity #3 directly.
- **Later:** multi-session comparisons and Codex token numbers. They need the
  evaluations above, not testers.

No dashboards or telemetry: `bitroot report` stays counts-only, and nothing is sent
automatically.

## 10. ADR proposals

- **ADR 0057** (exists): core tool set. Its results get added when the evaluation
  ends.
- **ADR 0058** (only if #2 is approved and measured): code pointers in briefings only
  above a confidence threshold.
- **ADR 0059** (when #5 is designed): the multi-session evaluation, as a pre-
  registered plan like `IMPORT_PLAN.md`.
- **No ADR** is needed for the metric: it is a reporting convention, kept in this
  document and in the benchmark reports.

## 11. Step 2 result: a pointer threshold does not help; the query does (offline)

Measured offline on 2026-12-09 with `scripts/pointer_eval/`, without running an agent.
The first briefing was replayed with its code scores for both evaluations' 16 tasks.
Each was scored against the files agents edited in 144 and 240 recorded runs.

**Thresholds.** No threshold rule works:

- The scores are flat: the 5th pointer usually scores within 20% of the 1st.
- Keeping only pointers within 90% of the top score raises precision from 11% to 19%,
  but cuts recall from 17% to 5%.
- Proposal #2 (ADR 0058, a confidence threshold) is **withdrawn**.

**The query.** Code search uses the prompt as written, generic words included ("task",
"code", "change", "summary", "let", …). Rule matching already drops these
(`memory_query`, `_TASK_WORDS`). Applying the same filter to the code query,
simulated:

| Task set | Pointers per briefing | Precision (edited) | Read or edited | Recall (edited) |
|---|---|---|---|---|
| Second evaluation, current | 4.2 | 11.1% | 15.0% | 16.7% |
| Second evaluation, filtered | 3.4 | **29.0%** | 32.9% | **28.0%** |
| First evaluation, current | 4.1 | 7.5% | 10.4% | 9.1% |
| First evaluation, filtered | 3.9 | **14.2%** | 21.1% | 10.8% |

- On both task sets, precision roughly doubles and recall does not fall.
- The evaluation's prompt wrapper exaggerates the problem. With the task text alone,
  the current code reaches 25.6% precision on the second set. Real prompts carry their
  own filler, so the filter matters outside evaluations too.
- Even filtered, most pointers miss. In these tasks the files agents edit are very
  predictable (the same 2 to 5 files in 9 of 9 runs), and the pointers often land on
  code that only shares a word, such as seed and dummy-data generators that mention
  "labels".
- Better pointers need retrieval changes (opportunity #3), not a cut-off.

These 32 tasks were not used to tune code retrieval before, but they have now been
looked at. Any later change to the pointers should be checked on tasks outside them.

**Implemented** as ADR 0058 (2026-12-09). The real implementation reproduces the
simulated numbers above. Rule selection on the 7 held-out sets is unchanged within
noise.

## 12. Step 3 result: no better pointer ranking at the same briefing length (offline)

Measured on 2026-12-09 with `scripts/pointer_eval/commits.py` and `score_commits.py`,
on the code after ADR 0058. Each task is a real commit:

- the commit message is the task text;
- the files the commit changed are the ground truth;
- the repository is indexed at a base commit before it.

The data sets:

- **Development:** 40 Plane commits.
- **Held out:** excalidraw (19), nest (31) and polar (26), 76 commits. These were
  never used to tune pointers.

The strategy was chosen on Plane before the held-out repos were scored (the choice
and the decision rule are recorded in the session notes).

| Held out, pooled (76) | Files named | Precision | Recall | At least one right |
|---|---|---|---|---|
| Current (top 5 symbols, grouped by file) | 3.3 | 28.1% | 26.5% | 60.5% |
| Top 3 file hits, then symbol files, 5 pointers | 4.9 | 21.2% | **38.2%** | **72.4%** |
| The same, capped at the current number of files | 3.3 | 23.3% | 24.4% | 56.6% |
| One file per symbol, 5 pointers | 4.5 | 22.2% | 31.7% | 63.2% |
| Top 3 symbol files + 2 related files | 3.6 | 22.6% | 28.5% | 60.5% |
| Seed, dummy, fixture and migration paths dropped | 4.5 | 22.2% | 31.7% | 63.2% |

- "Files then symbols" won on Plane (recall 38.4% → 51.2%) and on each held-out
  repository.
- **Its gain comes entirely from naming more files.** Capped at the number of files
  the current briefing names, it does worse than the current ranking on both sets.
- No strategy tried beats the current ranking at the same briefing length.
- Related files (imports and importers) add little.
- Path-noise filtering adds nothing beyond one pointer per file.

**Decision: no change ships (negative result).** The option left is a trade-off for
the owner:

- naming about 1.6 more files per briefing (one line each, roughly 25 tokens) would
  raise the chance that a pointer is right from 60% to 72%;
- that cost is resent every turn;
- whether agents would then explore less is unmeasured, and the recorded runs showed
  agents read only 16% of pointed files.

Better pointers need a different signal than text match. The next candidates are:

- files changed together in git history (co-change);
- the agent's own earlier edits in the session.

Both should be measured on this commit benchmark first.

## 13. Dead-code demotion and constants (offline, ADR 0089)

Measured on 2026-12-12 with `scripts/pointer_eval/deadcode.py` and `score_deadcode.py`
on fresh clones (bases in `docs/benchmarks/pointers/bases.txt`). Plane for development,
excalidraw, nest and polar held out (120 commits), bars written first
(`scripts/pointer_eval/DEADCODE_PLAN.md`).

| Held out, pooled (120) | Precision | Recall | At least one right |
|---|---|---|---|
| Current (parsers v4) | 27.2% | 27.6% | 67.5% |
| Unreferenced code ×0.5 | 26.3% | 26.5% | 67.5% |
| Constants as pointers | 27.0% | 27.9% | 65.8% |
| Constants indexed, not briefed (shipped) | 26.8% | 27.6% | 67.5% |

Neither signal improves briefing pointers. Constants are kept for search only.

