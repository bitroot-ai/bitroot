# Cross-agent validation: one BitRoot core for Claude Code and Codex

Milestone "Cross-Agent Validation", 2026-12-05, branch `cross-agent-validation`
(worktree `../BitRoot-xagent`; nothing merged into `main` while the frozen 240-run
evaluation runs from the main checkout).

**Question:** do Claude Code and OpenAI Codex, connected the way `bitroot setup`
connects them, reach the same core, project identity and memory store, so that what
one records the other is told?

**Short answer (measured):** yes, through every entry point the agents use: the
prompt hook (each agent's own event format), the MCP server (each agent's own server
configuration and client name) and the CLI. Five bugs were found on the way, four
fixed here with regression tests; the fifth and the main weaknesses need a decision
(see "Proposals"). **Not measured:** a live Codex session (plan quota exhausted until
2027-01-04) and a live cross-agent Claude run (the Pro-plan quota is in use by the
evaluation). Those are listed as pending, not passed.

Legend: **Measured** = observed by a test or a command below. **Hypothesis** = not
observed; the reason is given.

## 1. Audit of the integrations

| Path | Claude Code | Codex | Reaches |
|---|---|---|---|
| Prompt hook | `UserPromptSubmit` in `~/.claude/settings.json` (or `$CLAUDE_CONFIG_DIR`), command `[BITROOT_HOME=…] bitroot hook`, timeout 30 s | Same event in `$CODEX_HOME/hooks.json`, same command and entry shape, timeout 30 s; Codex runs it only after the user trusts it in `/hooks` | `cli/hook.py` → `interfaces/briefing.prompt_briefing` → `Core.brief` |
| MCP server | `claude mcp add --scope local bitroot -- bitroot mcp -p ROOT` (per folder) | `codex mcp add bitroot -- bitroot mcp` (user-level, one entry for every folder; the project is the server's working directory) | `interfaces/mcp/server.build_server` → `Core` |
| Writes | Only if a person adds `--allow-writes` to the server command; `bitroot setup` never does | Same | `record_engineering_memory` → `MemoryReviewService.submit` (suggest, or record by policy, ADR 0034) |
| CLI | `bitroot memory …` from the agent's shell | Same | `Core` |
| Store | `$BITROOT_HOME/bitroot.db` (default `~/.bitroot`), baked into the hook command and server env at install time | Same | One SQLite file, WAL |

**Same core — measured.** Every path opens `Core` on `Settings.from_env()`; no
module outside `interfaces/` names an agent except as data (`CLAUDE.md`/`AGENTS.md`
file names in `services/memory_import.py`, an example author in a comment). The API/UI
imports only `interfaces/worker.py` and its own security module: it is independent of
the agent adapters.

**Same project identity — measured.** Claude Code's server is given the root; Codex's
uses its working directory; the hook uses the event's `cwd`. All three call
`ProjectService.find_project`, which resolves symlinks and walks up to the registered
root. `test_both_agents_resolve_the_same_project` starts Codex's server from the
root, a subfolder, a symlinked root and a symlinked subfolder: one project id.
Codex 0.174 starts MCP servers in the folder it was launched in, and in `-C DIR` when
given (probe below, no model call): the assumption behind `bitroot mcp` without `-p`
holds for `codex exec`. **Hypothesis:** the same for the interactive TUI and the
desktop app (not probed).

**Each agent's hook format — measured.** Codex 0.174 embeds the JSON schemas of its
hook input and output (`user-prompt-submit.command.input` / `.output`, read from the
installed binary with `strings`). Its input carries `session_id, turn_id, cwd,
hook_event_name, model, permission_mode, prompt, transcript_path`; BitRoot reads only
`prompt`, `cwd` and `session_id`, which both agents send. The output BitRoot writes
(`hookSpecificOutput.{hookEventName, additionalContext}`) is within Codex's
`additionalProperties: false` schema; the tests assert that. Codex's hook `timeout` is
in seconds (its config also accepts `timeoutSec`), so the installed 30 means 30 s.

**Same memory store — measured,** with the caveat in weakness W3.

### Duplicated logic and agent-specific dependencies

- **Rule rendering twice.** `briefing._rule_line` (hook) and `server._rules_note`
  (MCP results) both format `- kind: title [stale] — body` with the same 240-character
  cut, with different stale labels (`[needs review]` vs `[may be out of date: its code
  changed]`). Low risk; one helper would do.
- **"Rules already given" state twice.** The hook keeps it per agent session on disk
  (`hook-sessions/`), the MCP server in memory per process. They do not share it, so
  an agent that has both can be given a rule by the hook and again in an MCP result
  tail. Costs context, not correctness.
- **Agent-specific code is confined** to `interfaces/cli/hook.py` (event and output
  shapes, settings files) and `interfaces/cli/agents.py` (how each agent registers a
  server). Claude Code and Codex differ only in data (settings path, note text) and in
  how the server is registered (`-p ROOT` vs working directory). Nothing to rewrite.

## 2. Cross-agent memory tests (automated, no model)

`tests/test_cross_agent.py` (16 tests, plus 4 for P1). Every step is a separate process against one
temporary `BITROOT_HOME`: `bitroot hook` fed each agent's own event, the MCP server
started with exactly the arguments `ClaudeCode.add_command` / `CodexCli.add_command`
produce (plus `--allow-writes` where a test writes), identifying as `claude-code` or
`codex-mcp-client` (Codex 0.174's MCP client name), and the CLI for a person's steps.

| Test | What it shows | Result |
|---|---|---|
| A `test_a_decision_recorded_by_claude_reaches_codex` | Claude Code's server suggests a decision; until a person approves it Codex's hook does not give it; after approval Codex gets it from its hook (subfolder `cwd`, output valid for Codex) and from its server (`retrieve_memory`, `retrieve_context`), labelled `claude-code`, `agent`, `asserted` | pass |
| B `test_b_finding_recorded_by_codex_reaches_claude` | With the project's policy recording bugs at once, Codex's server (started in `src/auth`) records a finding; Claude Code's hook briefs it, Claude Code's server returns it (`retrieve_memory`, and appended to `get_file_outline`), `memory list` shows author `codex-mcp-client` | pass |
| C `test_c_memory_and_briefing_state_persist_across_processes` | Memory and per-session briefing state survive fresh processes; a Claude Code session's "already given" state does not suppress a Codex session's briefing; a new session is briefed again | pass |
| C `test_c_memory_survives_a_killed_server` | A memory recorded over raw JSON-RPC, then SIGKILL of the server: the next session sees it; `bitroot doctor` healthy | pass |
| `test_both_agents_resolve_the_same_project` | see audit | pass |
| `test_conflicting_decisions_from_two_agents_are_both_shown_and_flagged` | Two contradicting decisions on one symbol: both briefed, `memory overlaps` pairs them; after a person retracts one, only the other is briefed | pass |
| `test_the_same_suggestion_from_both_agents_is_kept_once` | Same suggestion from both agents: one pending suggestion | pass |
| `test_concurrent_writes_from_both_agents_all_land` | Both agents' servers write 6 memories each concurrently while `bitroot index` runs: 12 land, doctor healthy | pass |
| `test_sessions_are_labelled_with_the_agent_whatever_tool_comes_first` | regression, bug 1 | pass (failed before the fix) |
| `test_the_hook_briefs_in_time_while_another_process_writes` ×2 agents | regression, bug 2 | pass (33.2 s before the fix) |
| `test_mcp_reads_answer_while_another_process_writes` ×2 agents | regression, bug 3 | pass |
| `test_the_hook_stays_silent_when_bitroot_is_broken` ×2 agents | corrupt database: no output, exit 0, error in `hook.log` | pass |

Plus `tests/test_cli.py::test_memory_anchors_resolve_against_the_project_from_anywhere`
(bug 4) and `tests/test_memory_review.py::test_two_agents_recording_the_same_memory_keep_one`
(bug 5). Each regression test was run against the code before its fix and failed.

### Live runs

| Run | Status |
|---|---|
| Codex MCP server start-up folder (`codex exec`, launch folder and `-C DIR`) | **Measured** with a throwaway `CODEX_HOME` holding no credentials and a probe server that only logs its `cwd`; Codex stopped at 401 before any model call, so no quota was used. Not a BitRoot run. |
| Codex hook live (Codex runs `bitroot hook`, the model gets the briefing) | **Pending**: needs a trusted hook (`/hooks`, not bypassed) and Codex quota (exhausted until 2027-01-04). The earlier pilot (`docs/benchmarks/real-pilot.jsonl`, 4 rows, 1 stopped by the usage limit) remains the only live Codex evidence. |
| Codex records, Claude Code follows (scripted, real models) | **Pending**: Codex quota. |
| `bitroot setup --agent codex` with 0.1.0b5 and the real Codex 0.174 (2026-12-08) | **Measured**, no model call. Isolated `CODEX_HOME`, `HOME` and `BITROOT_HOME`, on a scratch clone of excalidraw. Setup added `[mcp_servers.bitroot]` (command, `["mcp"]`, `BITROOT_HOME`) through `codex mcp add`. `codex mcp list` shows it enabled. The `UserPromptSubmit` hook went into `hooks.json`, with the `/hooks` trust note. |
| Codex quota (2026-12-08) | A one-line `codex exec` from an isolated `CODEX_HOME` (only the login linked in, then removed) returned "You've hit your usage limit … try again at Jan 4th, 2027 1:47 AM". Every live Codex row above waits until then. |
| `bitroot setup --agent gemini` with 0.1.0b6 and the real Gemini CLI 0.72.1 (2026-12-08) | **Measured**, no model call. Gemini CLI installed in `~/.cache/bitroot-agents/gemini` (not global); isolated `HOME` and `BITROOT_HOME`, scratch copy of excalidraw (1,142 files, 13 imported rules). Setup wrote `mcpServers.bitroot` (`mcp --all-projects`) and a `BeforeAgent` hook to `~/.gemini/settings.json`. `gemini mcp list` showed bitroot **Disabled**: Gemini 0.72 starts no MCP server, user-level ones included, in an untrusted folder. After the folder was trusted (`trustedFolders.json`, as Gemini's own prompt writes it) it showed **Connected**. Hooks are on by default (`hooksConfig.enabled: true`). `bitroot hook` given a `BeforeAgent` event answered `hookSpecificOutput.additionalContext` with a 2,377-character briefing in 1.6 s. Setup now tells Gemini users to trust the folder. |
| Gemini CLI live (the model gets the briefing) | **Measured** (2026-12-08), one prompt, Gemini CLI 0.72.1 with an AI Studio API key (`gemini-api-key`), scratch home, excalidraw copy. A personal Google login was refused first ("This client is no longer supported for Gemini Code Assist for individuals"). The default model, `gemini-3.1-pro`, has a free-tier limit of 0 (429), and `gemini-3-flash` was overloaded (503); `-m gemini-2.5-flash` answered. BitRoot recorded a `hook` briefing for every run, including the failed ones (before the model call). Asked whether it received a BitRoot briefing, the model quoted its first line exactly and listed the 9 imported excalidraw rules it was given (Types, Development Workflow, Crowdin, …). One prompt shows the briefing reaches the model, not that Gemini follows the rules. |
| `bitroot setup --agent opencode` with 0.1.0b6 and OpenCode 1.19.6 (2026-12-08) | **Measured**, no model call. OpenCode installed in `~/.cache/bitroot-agents/opencode` (not global); isolated `HOME`, `XDG_*` and `BITROOT_HOME`, excalidraw copy (1,142 files, 13 rules). Setup wrote `mcp.servers.bitroot` (`type: local`, command array) to `opencode.json`. `opencode mcp list` showed bitroot **connected**; `opencode debug config` resolved it as `mcp.bitroot`, so OpenCode accepts the nested `servers` form, though its documented form is the flat `mcp.bitroot`. OpenCode has no hook, so it gets BitRoot only through MCP tools. |
| OpenCode live (the model calls BitRoot) | **Measured** (2026-12-08), one prompt, free model `opencode/deepseek-v4.1-flash-free` (no key). The model listed all 12 BitRoot tools (as `bitroot_<tool>`), called `bitroot_retrieve_context` for "add a keyboard shortcut to toggle the grid", and quoted the imported excalidraw rule "Architecture Notes". One prompt shows the tools reach the model and work, not that the model calls them unprompted. |
| `bitroot setup --agent cursor` with Cursor 3.33.23 (2026-12-08) | **Measured**, no model call. Homebrew's `cursor` cask installs the app as "Grok Build.app" and links its CLI as `cursor`. In a scratch home, setup said "Cursor was not found": it looked only for `cursor-agent` or `~/.cursor`, which a fresh install lacks until first launch. Fixed: setup also accepts the `cursor` command or the app in `/Applications` (`57d78b6`). Then it wrote `mcpServers.bitroot` to `~/.cursor/mcp.json`, next to the servers already there, with a backup. |
| Cursor live (the model sees BitRoot's tools) | **Measured** (2026-12-08), one prompt by the owner in the Cursor app (0.1.0b5, BitRoot repo, 59 imported rules). Asked to list the tools from the bitroot MCP server, the agent listed them. Whether it then called `retrieve_context` was not reported, so a tool call through Cursor is not yet shown. |
| `bitroot setup --agent windsurf` with Windsurf 3.14 (2026-12-08) | **Measured**, no model call. Homebrew's `windsurf` cask installs the app as "Devin.app" (command `devin-desktop`, data folder `~/.devin`). Its code still reads MCP servers from `~/.codeium/windsurf/mcp_config.json`, the path BitRoot writes, so the format is now confirmed from the app rather than secondary sources. Setup missed a fresh install (no `windsurf` command, no config folder); fixed by also accepting `devin-desktop` or the app (`54b7e24`). |
| Windsurf live (the model sees BitRoot's tools) | **Measured** (2026-12-08), one prompt by the owner in the app's Cascade chat (BitRoot repo, BitRoot from the repo's dev copy). Asked to list the tools from the bitroot MCP server, Cascade listed them. Whether it then called `retrieve_context` was not reported. Windsurf has no hook in BitRoot; it gets BitRoot only through MCP tools. |
| `bitroot setup --agent copilot` with GitHub Copilot CLI 1.0.123 (2026-12-08) | **Measured**, no model call. Copilot CLI installed in `~/.cache/bitroot-agents/copilot` (not global). Setup wrote `mcpServers.bitroot` to `$COPILOT_HOME/mcp-config.json` and the briefing hook to `hooks/bitroot.json`. Run with a scratch `COPILOT_HOME` (not a scratch `HOME`: Copilot stores its sign-in in the macOS keychain, which a scratch `HOME` cannot reach). Copilot reported 2 MCP servers connected (GitHub's and bitroot). |
| Copilot CLI live (briefing and tools) | **Measured** (2026-12-08), one prompt by the owner, signed in as the owner; Copilot Fusion picked "MAI Code 2 Flash". The model quoted the briefing's first line exactly, listed all 12 BitRoot tools (as `bitroot-<tool>`), called `retrieve_context` for "add a keyboard shortcut to toggle the grid" after the owner approved it, and quoted the imported excalidraw rule "Uses pnpm workspaces for monorepo management". BitRoot's history recorded the MCP session as `copilot-cli 1.0.123` with 1 tool call. One prompt shows the hook and the tools work, not that Copilot follows the rules. |
| Copilot CLI per-prompt hook (ADR 0056) | **Measured** (2026-12-08). A test `userPromptSubmitted` hook printing `{"additionalContext": "The secret word is PELICAN."}` reached the model, which answered PELICAN. Setup then moved BitRoot's hook from `sessionStart` to `userPromptSubmitted`. A `copilot -p` run, told not to call tools, quoted the briefing's first line and two imported excalidraw rules. |
| OpenCode with `mcp.bitroot` (ADR 0056) | **Measured** (2026-12-08). Setup moved the older `mcp.servers.bitroot` entry to OpenCode's documented `mcp.bitroot`. `opencode mcp list` showed bitroot connected, and a free model called `bitroot_retrieve_memory`. |
| Cursor prompt hook (ADR 0056), 2026-12-16 | **Not confirmed.** BitRoot installs a `beforeSubmitPrompt` hook answering `additional_context`, chosen from the app's code; no live run has shown the briefing reaching Cursor's model. Cursor's forum has an open request to add `additional_context` to `beforeSubmitPrompt` (it exists for `sessionStart` and `postToolUse`) and a report that hook context is dropped before the model. Until a live check, treat Cursor as reached through MCP tools only. |
| Windsurf prompt hook | **Read from the app**, not run. Windsurf 3.14's `pre_user_prompt` hook can only block; its language server has no field for added context, so Windsurf stays MCP-only. |
| Core tool set (ADR 0057) | **Measured** (2026-12-09). Setup upgraded the Copilot CLI's entry to `--core-tools`. A `copilot -p` run listed the six core tools and called `retrieve_context`, which returned the expected excalidraw shortcut code. |
| Suggestions on by default (ADR 0059) | **Measured** (2026-12-09). A Copilot CLI run called `record_engineering_memory`; the convention appeared as pending in `bitroot memory suggestions` (by `copilot-cli`). |
| Claude Code live | **Not run** to keep the Pro-plan quota for the evaluation. That the hook briefing reaches a real Claude Code session is already observed in the evaluation's runs; the cross-agent part is the store, which the tests above exercise through the same entry points. |

## 3. Memory quality

All with existing measurement code; commands in section 6.

**Retrieval accuracy and relevance** (`scripts/recall_eval.py`, the hook's own code
path, rules matched by title; 8 tasks per set; "applicable" = rules a task's
`also`/`relevant` lists name):

| Set | Rules | Target rule briefed | Applicable rules briefed | Shown rules that do not apply | Median briefing |
|---|---|---|---|---|---|
| recall_holdout | 38 | 7/8 | 19/21 | 33/64 | 1,731 chars |
| recall_holdout | 294 | 8/8 | 19/21 | 34/64 | 1,668 |
| recall_holdout2 | 38 | 7/8 | 16/18 | 42/64 | 1,474 |
| recall_holdout2 | 294 | 5/8 | 13/18 | 46/64 | 1,488 |
| recall_holdout3 | 38 | 7/8 | 13/19 | 41/64 | 1,505 |
| recall_holdout3 | 294 | 7/8 | 12/19 | 40/64 | 1,497 |
| memory_bench (`recall`), base / scale | 20 / scale | 8/8, 8/8 | – | – | – |

Totals over the three held-out sets: target rule briefed 41/48; 236 of 384 rules
shown (61%) do not apply. These sets are dev sets now (ADR 0039 note), so the numbers
describe the current ranking, not a held-out result. **Per agent:** the briefing is
the same function for both agents; `scripts/cross_agent_quality.py` checks that
Claude Code's and Codex's events give byte-identical briefings: 4/4 prompts.

**Duplicates and conflicts across agents** (`scripts/cross_agent_quality.py`: each
agent's server records one memory of each labelled pair under the `record` policy;
scored by BitRoot's own overlap check `domain/memory.find_overlaps`; result in
`docs/benchmarks/cross-agent-quality.json`):

| Label | Pairs | Caught | Missed |
|---|---|---|---|
| duplicate | 5 | 3 (1 kept once by the bug-5 fix, 2 flagged as same code or similar title) | "Sessions expire after 30 minutes" / "Session lifetime is half an hour" (different files); two notes about `send()` blocking (notes are not normative, titles share no words) |
| conflict | 3 | 2 (same symbol or same file) | "Logout must revoke the token" (`session.py`) / "Tokens are never revoked on logout" (`tokens.py`) |
| distinct | 2 | 0 false flags | – |

Six further pairs across the labelled ones were flagged (two rules on one file):
prompts to compare, by design. The overlap check is anchor- and word-based: it catches
agents writing about the same code; paraphrases about different code are missed. The
set is small (10 pairs) and written by the same author as this report.

**Stale memories** (same script): 6 memories anchored to an edited symbol and a
deleted file. Flagged `needs review`: **0/6 before re-indexing, 6/6 after, 0 false
flags.** Before P1 the hook and MCP paths read the last index and never refreshed
it, so after an agent edited or deleted code, later briefings showed stale rules
unmarked and pointed at deleted code until someone ran `bitroot index` (seen by hand:
after deleting `src/other.py`, the next briefing listed `src/other.py:1 other`).
**After P1 (section 6):** each agent's own reads flag **6/6 before any re-index**
(Claude Code 6/6, Codex 6/6, through their MCP servers); a person's
`bitroot memory list --review` still shows 0/6 until something refreshes the index,
because CLI reads do not refresh.

**Context latency** (`scripts/cross_agent_latency.py` on a temporary clone of
`~/Projects/plane`, 4,625 indexed files, 14,450 symbols; machine also running the
evaluation):

| | Claude Code | Codex |
|---|---|---|
| Hook, end to end incl. process start (median / p90, n=10) | 1,114 / 1,196 ms | 1,316 / 1,342 ms |
| MCP server start to tool list | 1,577 ms | 1,512 ms |
| `retrieve_context` (median / p90, n=10) | 161 / 182 ms | 191 / 210 ms |

An earlier run of the same measurements (ad hoc, less load) gave hook medians of
800 / 797 ms and `retrieve_context` 106 / 111 ms; the difference between agents is
within run-to-run noise (same code path). `IndexService.refresh` with nothing changed:
median 204 ms (115 ms in the earlier run): the price of refreshing before a briefing.

## 4. Failure scenarios

| Scenario | How | Result |
|---|---|---|
| BitRoot busy (another process holds the write lock: an index run, another agent's server) | tests hold `BEGIN IMMEDIATE`; probe on plane | **Bugs 2 and 3**, fixed: hook took 33.4 s (agents allow 30 s) and MCP read tools failed after 32.7 s. Now: hook briefs in ~2 s, reads answer, history/session bookkeeping is skipped and logged |
| BitRoot broken (corrupt database) | test | Hook prints nothing, exit 0, error in `hook.log`; agent's prompt goes through |
| BitRoot home unwritable / home path is a file | probe | Hook prints nothing, exit 0 |
| `bitroot` executable missing | not testable here | **Hypothesis:** the agent reports a failed hook (exit 127) and continues; Claude Code blocks only on exit 2. Not observed for Codex |
| Empty project (git repo, no files) and bare folder (no git) | probe | `setup` registers, 0 files; hook prints nothing; exit 0 |
| Large repository | temp clone of plane (`git clone --local --no-hardlinks`; the original untouched) | First index 9.3 s; re-running `setup` 2.3 s; latency above |
| Modified files | probe + quality script + test | Before P1: rule marked `[needs review]` only after re-indexing (W1). After P1: marked in the next briefing, both agents |
| Deleted files | same | Before P1: the briefing pointed at the deleted file. After P1: rule marked, file gone from the pointers |
| Conflicting updates from two agents | tests | Both shown and paired by `memory overlaps`; two agents superseding the same memory: the second gets `Memory … is superseded, not active` (exit 1), no corruption |
| Same memory from two agents | test | **Bug 5**, fixed |
| Concurrent writes from both agents during a re-index | test | All land, doctor healthy |
| Interrupted indexing | plane clone, `bitroot index` SIGKILLed at 0.8, 1.5 and 3 s | Whole run rolled back ("never indexed"); hook silent meanwhile; `doctor` warns and suggests `--repair`; the next `index` completes (4,625 files) |
| Agent killed mid-session | test (SIGKILL after a write) | Write kept; next session sees it |

## 5. Results

### Confirmed capabilities (measured)

1. One store, one core: a memory recorded through either agent's MCP server, or the
   CLI, reaches the other agent's hook briefing and MCP tools, across fresh processes.
2. One project identity from the root, subfolders and symlinked paths, for both
   agents' server configurations and the hook.
3. Provenance survives the crossing: author = the recording agent's MCP client name,
   source `agent`, confidence `asserted`; agent memories wait for a person by default
   (ADR 0034) and are invisible to the other agent until approved.
4. Per-session briefing state is per agent session; sessions do not suppress each
   other.
5. The hook's output is valid for Codex 0.174's schema; both agents get identical
   briefings for the same prompt.
6. Concurrent writes from both agents and a re-index are safe; interrupted indexing
   rolls back; a corrupt or missing store never blocks the agent's prompt.
7. Codex starts MCP servers in its working folder (`codex exec`, with and without
   `-C`).

### Bugs (all with regression tests)

| # | Bug | Severity | Fix | Commit |
|---|---|---|---|---|
| 1 | MCP sessions recorded with no agent name unless the first tool call was `retrieve_context` | Low (history/UI provenance) | Read the client name on the first call of any tool (`_Server.call_tool`) | `5842256` |
| 2 | Hook took ~33 s when another process held the write lock (SQLite busy timeout 30 s, agents' hook timeout 30 s): briefing lost | High (silent loss of the briefing whenever an index run or another agent writes) | `Core.bookkeeping`: history writes wait 2 s, then are skipped and logged | `a8cc035` |
| 3 | MCP read tools waited ~33 s then failed under the same condition (session bookkeeping on every call) | High | Same mechanism for session start, touch and end | `a8cc035` |
| 4 | `bitroot memory add -p ROOT -f src/x.py` failed ("outside project") unless run from the root; MCP takes the same path from the root | Low | Relative anchor falls back to the project root | `206cb13` |
| 5 | Under the `record` policy the same memory from two agents became two active memories | Medium | Duplicate check runs for every agent submission | `ee83930` |

### Architectural weaknesses (not changed: they need a decision)

- **W1 Staleness depended on someone re-indexing** (hook and MCP read the last
  index; 0/6 flagged before re-indexing). **Addressed by P1** below; what remains: a
  change of more than 200 files (a branch switch) is still left to `bitroot index`
  or the watcher, and CLI reads do not refresh.
- **W2 Agents cannot record memories as set up.** `bitroot setup` never adds
  `--allow-writes`, so cross-agent memory needs a person to edit each agent's server
  command. Meanwhile an agent can shell out to `bitroot memory add`, which defaults to
  `--source human`: the memory is recorded as the user's, `verified`, bypassing the
  review ADR 0034 sets for agents. (Claude Code sets `CLAUDECODE=1` in its shell;
  Codex's equivalent was not checked.)
- **W3 The store is fixed per agent at install time.** `BITROOT_HOME` is baked into the
  hook command and server env. Installing for Claude Code with one home and Codex with
  another (or re-running setup with a temporary home) silently splits the agents'
  memory, and the hook is user-global, so it retargets every project. Seen on this
  machine: `~/.codex/hooks.json.bitroot-backup` holds a BitRoot hook pointing at a
  scratch `BITROOT_HOME` from an earlier pilot. Nothing checks that agents share one
  home.
- **W4 Overlap detection is anchor- and word-based.** Paraphrased duplicates and
  conflicts anchored to different code are missed (2/5 duplicates, 1/3 conflicts).
- **W5 Relevance.** 61% of rules shown do not apply (held-out sets); recall misses are
  meaning-only matches (see ADR 0039 note). Same for both agents.
- **W6 Two "already given" states** (hook on disk, MCP in memory) and two rule
  renderers (audit above).

## 6. Proposals, in priority order (not implemented: approval needed)

| # | Change | Why | Size | Architectural? |
|---|---|---|---|---|
| P1 | **Done (approved 2026-12-05), see below.** Refresh the index before agents' reads | W1 | S–M | Yes |
| P2 | `bitroot doctor` (and `setup --agent print`) report each agent's configured hook/server command and `BITROOT_HOME`, warning when they differ from the current one | W3 | S | No (read-only report) |
| P3 | CLI `memory add` from an agent's shell defaults to `--source agent` and goes through `memory_review.submit` (detect `CLAUDECODE`, a Codex marker, or an explicit `BITROOT_AGENT`) | W2: provenance and review are bypassed today | S | Yes: changes the CLI's trust model |
| P4 | `bitroot setup --allow-writes` (asked, off by default) for Claude Code and Codex, now that agent memories are suggestions (ADR 0034) | W2: cross-agent memory without hand-editing configs | S | Yes: product decision (execution plan step 5) |
| P5 | One rule renderer for hook and MCP; share the "given" set via the hook-session file keyed by the agent's session id when the MCP client passes one | W6 | S | No |
| P6 | Live cross-agent runs: Claude Code records (writes on), Codex follows, diff checked as `memory_bench.py` does; then the reverse | Close the pending rows | M | No; needs Codex quota (2027-01-04) |
| P7 | Semantic duplicate/conflict hints across different anchors (e.g. shared identifiers in bodies, same-module anchors) without a model in the core | W4 | M | No |

### P1, auto-refresh before agents' reads (implemented on this branch)

`Core.refresh_before_reading(path)` runs `IndexService.refresh` with two bounds and
reports what happened. The hook calls it before every briefing; the MCP server before
a tool call, at most once every 2 s, for its own project (a tool naming another
project reads that index as it is).

- More than `REFRESH_MAX_CHANGED` = 200 files added, changed or deleted, or a project
  never indexed: nothing is parsed or written (`too_large`); the read uses the index
  as it is. The count is taken from the scan before any parsing
  (`IndexService.refresh(max_changed=…)`, `RefreshTooLarge`).
- Another writer holds the lock for more than 2 s: skipped (`busy`), logged by the
  hook; the next read catches up.
- `BITROOT_AUTO_REFRESH=off` turns it off (`Settings.auto_refresh`).
- A hook process killed mid-refresh leaves a "running" run row, which
  `recover_interrupted` already marks failed on the next index (the data is committed
  atomically or not at all).

Measured on the plane clone, paired and interleaved, n=12 each (Codex event):

| Hook end to end | Median |
|---|---|
| auto-refresh off | 1,088 ms |
| on, nothing changed | 1,265 ms (+~0.18 s) |
| on, one file edited since the last index | 2,370 ms (+~1.1 s: a real index run; the per-run cost on a 4,625-file project is the next thing to look at if this matters) |

Tests: `test_briefings_follow_edited_and_deleted_code_without_reindexing` (both
agents' hook events and Codex's MCP server; fails with `BITROOT_AUTO_REFRESH=off`),
`test_a_large_change_is_left_to_the_indexer`, `test_refresh_gives_way_to_another_writer`,
`test_mcp.py::test_tools_see_code_changed_since_the_last_index`;
`test_refresh_index_picks_up_new_code` now runs with auto-refresh off, the case it is
about.

## 7. Reproduce

From the worktree (`uv sync --all-extras` once):

```bash
uv run pytest tests/test_cross_agent.py -v
```

```bash
uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy
```

```bash
uv run python scripts/cross_agent_quality.py --out /tmp/cross-agent-quality.json
```

```bash
for s in recall_holdout recall_holdout2 recall_holdout3; do for v in small scale; do uv run python scripts/recall_eval.py run --suite scripts/$s --variant $v --out /tmp/$s-$v.jsonl && uv run python scripts/recall_eval.py report /tmp/$s-$v.jsonl | tail -1; done; done
```

```bash
uv run python scripts/memory_bench.py recall --work /tmp/mb-base --variant base && uv run python scripts/memory_bench.py recall --work /tmp/mb-scale --variant scale
```

Large repository (the original is only read):

```bash
git clone -q --local --no-hardlinks ~/Projects/plane /tmp/xa/plane && export BITROOT_HOME=/tmp/xa/home && uv run bitroot setup /tmp/xa/plane --agent none && uv run python scripts/cross_agent_latency.py /tmp/xa/plane
```

Interrupted indexing (repeat with other delays):

```bash
export BITROOT_HOME=/tmp/xa/home2 && .venv/bin/bitroot init /tmp/xa/plane && (.venv/bin/bitroot index /tmp/xa/plane & P=$!; sleep 1.5; kill -9 $P) ; .venv/bin/bitroot status /tmp/xa/plane; .venv/bin/bitroot doctor /tmp/xa/plane; .venv/bin/bitroot index /tmp/xa/plane
```

Codex's MCP start-up folder (empty `CODEX_HOME`, no credentials; Codex stops at 401
before any model call). `probe.py` is a minimal stdio MCP server that appends
`os.getcwd()` to `$PROBE_LOG`:

```bash
mkdir -p /tmp/cx/home /tmp/cx/ws/sub && cd /tmp/cx/ws/sub && env -u OPENAI_API_KEY CODEX_HOME=/tmp/cx/home codex exec --skip-git-repo-check -c 'mcp_servers.probe.command="python3"' -c 'mcp_servers.probe.args=["/tmp/cx/probe.py"]' -c 'mcp_servers.probe.env={PROBE_LOG="/tmp/cx/log.jsonl"}' "hi" < /dev/null; cat /tmp/cx/log.jsonl
```

Codex's hook schemas:

```bash
strings -n 8 "$(find "$(npm root -g)/@openai/codex" -type f -name codex -size +1M | head -1)" | grep -A60 'user-prompt-submit.command.input'
```

Suite at the end of this milestone: 404 passed (386 before; +16 cross-agent, +1 CLI,
+1 review); with P1: 409 passed (+4 cross-agent/MCP refresh tests, +1 for the
`refresh_index` test split). Ruff and mypy clean.
