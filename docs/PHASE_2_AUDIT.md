# Phase 2 audit: external validation and reliability

2026-12-16, at `1e81e7b` (0.1.0b22 + ADR 0098). Stage 1 of Phase 2: read-only except
one unambiguous doc fix (README said the installer serves 0.1.0b20; it serves b22).

Labels: **[verified]** checked today by running code, tests or commands;
**[recorded]** taken from a committed doc or benchmark, not re-run today;
**[hypothesis]** an explanation not yet tested.

## 1. Architecture overview

One Python package (`src/bitroot`, Python 3.12), layered (`docs/architecture.md`):

- **domain/**: memories, evidence kinds, provenance, scopes, git history types.
- **storage/**: one SQLite database per user in `~/.bitroot` with migrations
  (`storage/migrations/`, 14+). Nothing leaves the machine unless the user runs a
  command that needs the network (`--reviews`, `feedback`).
- **services/**: indexing (files, symbols, relationships, HTTP routes, git history),
  search and ranking, memories, review of suggestions, observed knowledge, imports and
  transfer, change impact.
- **core.py**: one `Core` object wires the services; every interface goes through it
  (API-first).
- **interfaces/**: CLI (Typer), the briefing hook (`interfaces/cli/hook.py` adapters for
  Claude Code, Codex, Gemini CLI, Copilot CLI, Cursor; `interfaces/briefing.py` builds
  the text), the MCP server (`interfaces/mcp/server.py`, stdio), a local HTTP API and a
  browser UI (`interfaces/api/`).

The two paths into an agent are **the hook** (pushes a briefing into each prompt) and
**the MCP server** (tools the agent may call). The evaluation showed Claude Code calls
the tools rarely (3 times in 144 runs, ADR 0050), so the hook carries nearly all value.

## 2. Capability inventory [verified: present in code and covered by tests]

| Capability | Where | Default |
|---|---|---|
| Indexing, incremental refresh before each briefing | services/indexing, core | on |
| Memories with provenance, anchors, typed evidence (ADR 0062) | services/memory | on |
| Import of CLAUDE.md / AGENTS.md / ADRs as rules | `bitroot setup` | on |
| Briefing hook, 5 agents' hook formats | interfaces/cli/hook.py | on after setup |
| MCP server, core tool set for hook-briefed agents (ADR 0057) | interfaces/mcp | on |
| Agent suggestions, person approves (ADR 0059) | `record_engineering_memory` | on |
| Capture prompt, Stop question, stated-rule listening (0060, 0075, 0076) | briefing, hook | on |
| Observed knowledge: build commands, fix commits (0063); review comments (0098) | `memory observe` | manual; `--reviews` opt-in |
| Freshness: anchored rules flagged when code changes (0064) | core | on |
| Secret refusal on memories and suggestions | memory_review | on |
| Change impact, callers and covering tests | `bitroot changes`, MCP | on |
| Session handover (0093) | hook | **opt-in** `BITROOT_HANDOVER=on` |
| Edit-time rule reminder (0092) | hook | **opt-in** `BITROOT_REMIND=on` |
| Savings note, command-output squeeze (0081–0083) | hook, `savings` | note on; squeeze opt-in |
| doctor, report, history, feedback, browser UI | CLI, api/ui | on |

## 3. Confirmed strengths

- **Rule adherence on real tasks [recorded]:** 24% of checked rules broken with no
  help vs 4–5% with BitRoot over 16 tasks (`docs/benchmarks/real-tools.md`).
- **Learning a stated rule [recorded]:** 0/12 next-session violations vs 11/12 without
  memory (ADR 0076), at +3% tokens. Small sample, one author built rules, prompts and
  extractor (scorecard caveat).
- **Fast and robust hook [recorded, QA 2026-12-15]:** median 37 ms, p90 84 ms; a
  malformed event exits 0 and is logged so the agent is never blocked.
- **Install [recorded]:** live installer in 5 s; setup on a 241-file repo under 3 s.
- **Trust model [verified by tests]:** suggestions never become memories without a
  person; system-sourced suggestions are never auto-recorded even under a RECORD policy
  (`test_observes_commands_and_fix_commits_as_pending_system_suggestions`).
- **Engineering hygiene [verified]:** 567 tests pass, ruff and mypy clean; 98 ADRs;
  every benchmark row committed, including negative results (ADRs 0085, 0088 rejected
  and reverted).

## 4. Confirmed weaknesses

- **Code pointers (4/10) [recorded]:** agents read 16% of named files; on 120 held-out
  commits ~27% of briefed files are ones the commit changed. QA2-2 reproduced it on
  an unfamiliar repo.
- **Token cost (3/10) [recorded]:** median input 164k with BitRoot vs 115k with no
  rules on single prompts; 1.03× no rules over 4-prompt sessions (ADR 0084). BitRoot
  does not save tokens against "no rules" today; it does against a large rules file
  (0.74×).
- **Test hygiene in long sessions [recorded, docs/benchmarks/session.md]:** BitRoot
  sessions left failing tests in 5 of 6 sessions vs 1 of 6 for a rules file. One cause
  found: briefings point at code, not the tests that cover it, so agents add new test
  files and leave dependent tests stale [hypothesis for the cause, fact for the counts].
- **Zero external evidence [verified]:** the feedback repo has one issue, a closed
  self-test; the tester wall is empty. Every number above comes from the owner's
  machine, tasks written by the same team, mostly Claude Code.
- **Codex has no token data with BitRoot [recorded, TOKEN_EFFICIENCY_AUDIT §1].**

## 5. Open bugs

| ID | Severity | Status today |
|---|---|---|
| QA2-2 pointers go to the wrong half of a repo | high | open [recorded]; cause analysis below |
| QA2-3 three version numbers | medium | **partly fixed**: repo, `__init__` and installer say b22 [verified]; PyPI b21 and `server.json` b21 until the owner uploads |
| QA2-5 unknown MCP arguments ignored | low→**medium** | **reproduced today**: `analyze_change_impact(symbol="foo")` raised no argument error; the call proceeded. An agent reading an empty impact as "nothing depends on it" is a trust risk, so raised to medium |
| Stale tests in long sessions | medium | open, cause hypothesised |

**QA2-2 root cause [hypothesis, supported by QA trace]:** the code query is built from
prompt words ("users", "items", "list"); in a full-stack repo the many frontend files
that share them outrank three backend files. The ranker has no notion of the task's
layer (schema/write → models, crud, routes, migrations). Two levers already exist in
the index and are unused for pointers: relationships (what imports what) and git
co-change. Co-change briefing was piloted and rejected (ADR 0088), so the next try must
be different and measured on held-out commits, not tuned on the QA task.

**QA2-5 root cause [verified]:** `_Server.call_tool` passes arguments straight to the
MCP library (`mcp` 2.3.0), whose argument model ignores extra keys. Fix: check the
argument names against each tool's input schema before dispatch and return a tool
error naming the valid ones. Small, contained, backward-compatible for correct callers.

## 6. Technical debt relevant to external testing

- `docs/TECHNICAL_DEBT.md` exists; not re-audited today.
- **Opt-in features with no off-ramp in docs:** handover and reminders are behind env
  flags, documented only in the install message. Testers will not find them; that is
  intended until measured, but the onboarding must not promise them.
- **Release process is manual and two-channel:** the site wheel and PyPI are built and
  uploaded separately; b21's source commit was never recorded (QA2-3).
- **sdist must never be uploaded:** it would leak CLAUDE.md, marketing/ and personal
  details. Only the wheel is safe [recorded, b22 release notes]. This is a sharp edge
  in the release checklist.
- **Scope growth in this session:** ADR 0098 (review-comment learning) was built on
  2026-12-16, before Phase 2's "no new features" instruction. It is opt-in and unmeasured.

## 7. Risks to developer trust

1. **Wrong or empty answers that look authoritative:** QA2-5 (empty impact), pointers
   into the wrong layer. A tester who follows a wrong pointer once stops reading them.
2. **Cost surprise:** a tester who watches tokens sees ~40% more input than no rules on
   short tasks. The site's claims are against a rules file and a code-graph tool, which
   is true, but a tester's baseline is often "nothing".
3. **Broken tests left behind** in long sessions (see §4).
4. **Version confusion** between `pip install` and the installer.
5. **Suggestions piling up or being noise:** observed fix-commit suggestions on BitRoot's
   own repo are mostly release chores ("Fix the bars for…"), not lessons. On a tester's
   repo the review queue could look like spam [hypothesis from today's dry run].

## 8. Missing documentation

- A **tester quickstart** that is one page and assumes no internals. `docs/beta/RECRUITMENT.md`
  has the messages and questionnaire, but onboarding is spread over README, site/setup
  and the install message.
- A **release checklist** (now in `PHASE_2_EXECUTION_PLAN.md` §F).
- **Known limitations** stated for testers (pointers, tokens, Codex token data).
- A **privacy page**: "nothing leaves your machine except commands that say so".
  Listed in ROADMAP_VALIDATION P4.3, not written.

## 9. Contradictions between docs and implementation

| Doc | Says | Reality | Action |
|---|---|---|---|
| README.md:84 | installer serves 0.1.0b20 | serves 0.1.0b22 | **fixed today** |
| server.json | 0.1.0b21 | repo is b22 | update after PyPI upload |
| SCORECARD.md | heading dated 2026-12-09, "5.5 / 10" | evidence rows were updated through ADR 0089 and 0084 | add a "last updated" line; no score change |
| SCORECARD "Reaching 9/10" step 3 "capture that works" | listed as future | ADR 0076 met it for stated rules | mark partly done when next edited |
| PRODUCT ask (this prompt) | "Seven agents checked live" | true for connection (`CROSS_AGENT_VALIDATION.md`); briefing quality measured mainly on Claude Code | say "connected and checked" not "validated" |

## 10. Recommended priorities

1. Fix QA2-5 (small, trust).
2. Publish b22 to PyPI (owner, 2FA) and align `server.json`.
3. Write the one-page tester quickstart and limitations; open recruitment.
4. Pointer work (QA2-2) as an offline held-out experiment, not a QA-task tweak.
5. Covering-tests in the briefing (stale-tests finding), measured on the session task.
6. Run the pending live QA task (archive item) on 2026-12-18.

Everything else waits for tester evidence.
