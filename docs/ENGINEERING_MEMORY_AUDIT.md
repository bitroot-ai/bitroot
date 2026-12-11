# Self-learning engineering memory: audit and design

Date: 2026-12-09, against `main`. This is an audit and design only: no code,
migration or dependency changes. Statements about the code cite files. Statements
about value are marked **measured** (with the source) or **hypothesis**.

## 1. What exists today

| Question | Answer | Where |
|---|---|---|
| Memory functionality | Typed engineering memories: kinds `decision`, `constraint`, `convention`, `bug`, `fix`, `instruction` and `note`; statuses `active`, `superseded` and `retracted` | `domain/memory.py`, ADR 0006 |
| Creation | **People:** `bitroot memory add`, the HTTP API (ADR 0011) and the browser UI (`bitroot serve`, ADR 0012). **Import:** `CLAUDE.md`, `AGENTS.md`, `.github/copilot-instructions.md`, `.cursor/rules` and ADRs become memories with `SourceType.SYSTEM` (ADR 0021, 0048). **Agents:** `record_engineering_memory`, which only exists when the MCP server runs with `--allow-writes`. **Transfer:** export and import as JSON and CSV (ADR 0037) | `services/memory.py`, `memory_import.py`, `memory_transfer.py`, `interfaces/mcp/server.py` |
| Storage | Local SQLite under `~/.bitroot`, with migrations. Memories, an append-only event log (`created`, `verified`, `superseded`, `retracted`, each with actor, time and detail), suggestions and context history | `storage/memory.py`, `storage/suggestions.py`, `storage/history.py` |
| Retrieval | Briefing hook on each prompt; MCP `retrieve_memory` and `retrieve_context`; rules attached to any tool result that names their files; ranking by text, anchors, concerns, scope and severity (ADR 0031, 0039, 0041, 0043, 0044, 0047) | `services/search.py`, `interfaces/briefing.py` |
| Across sessions | Yes: memories are stored, not held in a conversation | storage |
| Across agents | Yes: one store, one MCP server and one hook for Claude Code, Codex, Gemini CLI, Copilot CLI, Cursor, Windsurf and OpenCode. **Measured:** `test_a_decision_recorded_by_claude_reaches_codex` and `test_b_finding_recorded_by_codex_reaches_claude` (`tests/test_cross_agent.py`), plus `docs/benchmarks/realworld-cross-agent.json` | `tests/test_cross_agent.py` |
| Links to code | **Anchors** to files and symbols, with the content hash at anchoring time. Commits, PRs and sessions are linked only through one free-text `provenance.source_ref`. Tests and ADRs are linked only as file anchors, with no typed relation | `Anchor`, `Provenance` |
| Stale memories | `freshness()` flags `anchor_changed` and `anchor_missing` (by hash) and `aged` (review interval). Briefings mark such rules `[needs review]`. `verify` re-records the hashes | `services/memory.py:283`, ADR 0016, 0032 |
| Conflicts | `possible_contradictions`: guidance anchored to the same code, and titles that look alike. Shown as prompts to compare, never as verdicts. Overlaps are listed by `bitroot memory overlaps` | `domain/memory.py`, ADR 0016 |
| Trust | `capped_confidence`: only a person's memory enters as `verified`; agents and imports get at most `asserted`, and `inferred` is for derived knowledge. Agents' memories are **suggestions**, invisible to search and briefings until a person approves them (ADR 0034). A policy per kind (`review` or `record`) can only be changed by people, never over MCP | `domain/memory.py`, `services/memory_review.py` |
| Correction | `supersede` (a new memory replaces an old one, linked both ways), `retract` with a reason, `verify`; all recorded as events | `services/memory.py` |

**The brief's required metadata is nearly all present already:**

- unique ID, kind, content (title and body);
- project scope; module scope through anchors and `scope` (ADR 0047);
- provenance (source type, author, `source_ref`);
- confidence and verification (`last_verified_at`);
- created and updated timestamps, and freshness;
- relationships to code (anchors).

The brief's three classes of knowledge already have names here:

| The brief's term | BitRoot today |
|---|---|
| Observed | `SourceType.SYSTEM`, confidence capped at `asserted`, as imports use it |
| Inferred | `Confidence.INFERRED` |
| Developer-approved | `Confidence.VERIFIED` |

## 2. Capability gap analysis

| Lifecycle step | State | Gap |
|---|---|---|
| Engineering activity | BitRoot sees prompts (hook), tool calls (MCP), the index and git history | — |
| **Knowledge extraction** | **Weakest link.** Agents can suggest memories only with `--allow-writes`, and `bitroot setup` never adds it (checked in `setup.py` and `agents.py`). So under the default setup **no agent can suggest anything**. The core has no AI (a product constraint), so BitRoot does not extract knowledge from activity itself | The suggestion tool is off by default. There is no prompt to record a discovery at the moment it happens. There is no deterministic "observed knowledge" from git, CI or build files |
| Verification | Strong: suggestion, approval and verification are separate steps by people | The review queue is CLI and UI only. Nothing tells a person suggestions are waiting |
| Persistent memory | Strong | Evidence is one free-text `source_ref` plus anchors: there is no list of typed evidence (commit, test, ADR, session) |
| Intelligent retrieval | Measured: 102 of 112 held-out tasks get their target rule (ADR 0058's run). Rule-following matches a rules file at ~300 rules (ADR 0050) | Retrieval of **discoveries** (bugs, fixes, workflows) has never been measured, only of rules |
| Engineering work | — | — |
| Knowledge update | Hashes flag changed code, and supersede, retract and verify exist | Nothing prompts an update when a task changes anchored code: the flag waits for someone to look |

Measured context:

- In every evaluation so far, MCP writes were off. Agents called BitRoot's tools 3
  times in 144 runs (ADR 0050).
- Whether agents would suggest useful memories when allowed has **never been
  measured**.

## 3. Proposed architecture

The logical components the brief names map onto existing modules. **No new services,
processes or dependencies.**

| Component | Exists as | Change proposed |
|---|---|---|
| Memory Engine | `services/memory.py` and `storage/memory.py` | Typed evidence (below) |
| Learning Pipeline | `services/memory_review.py` (suggest → approve) and `memory_import.py` | (a) agents can suggest by default; (b) a capture prompt at the right moment; (c) observed knowledge from git and build files, deterministic and suggested, never auto-trusted |
| Evidence Engine | `Anchor` hashes, `Provenance.source_ref` | Typed evidence list |
| Retrieval Engine | `services/search.py`, `interfaces/briefing.py` | None for the loop; ranking work continues separately |
| Freshness Engine | `MemoryService.freshness`, ADR 0032 | Surface "this task changed code that N memories are anchored to" after edits, through `analyze_change_impact`, which already lists memories to re-check |
| Relationship Engine | `services/relationships.py`, anchors | Evidence links commits and tests to memories; no new graph |

## 4. Memory lifecycle and data model

The minimal reliable loop, with each step on an existing mechanism:

1. **Activity.** The agent works; BitRoot briefs it (hook) and serves tools (MCP).
2. **Capture: the agent suggests a candidate.** Only with evidence: anchors are
   required for `bug`, `fix`, `constraint` and `convention`. Recorded as `SourceType.AGENT`, `asserted`,
   **pending**.
3. **Capture: BitRoot observes candidates (proposal).** Deterministic, with no AI:
   - test, build and lint commands from `package.json`, `pyproject.toml`, `Makefile`
     and CI files, as `instruction` suggestions anchored to that file;
   - a commit whose message says it fixes something, as a `fix` suggestion anchored to
     the files it changed, with the commit as evidence.

   Both are `SourceType.SYSTEM` and pending.
4. **Verify.** A person approves (the memory becomes `active`, still `asserted`), or
   approves and verifies, or rejects with a reason. Policies may set `record` per kind,
   for teams that choose to.
5. **Persist,** with events.
6. **Retrieve:** briefings and tools, with `[needs review]` on stale items (exists).
7. **Update.** Anchored code changes → `anchor_changed` → a person verifies,
   supersedes or retracts (exists). An agent may suggest a superseding memory
   (`supersedes=`), which a person reviews (exists).

**Data model: one addition.** Replace the single `source_ref` with an **evidence list**,
keeping `source_ref` readable for compatibility:

```
Evidence { kind: commit | file | test | adr | session | issue | url,
           ref: str,              # sha, path, test id, URL, session id
           hash: str | None,      # content hash where it applies (file, test)
           noted_at: datetime }
```

- **Commit** evidence gives traceability to the change.
- **Test** evidence lets a memory say "this test enforces it".
- **ADR** evidence links decisions to their records.
- It is one table with a foreign key to the memory, and one migration.

Nothing else in the brief's metadata list is missing.

## 5. Security and trust requirements

All of these already hold except where marked **new**:

- Local only:
  - nothing leaves the machine;
  - `bitroot report` is counts-only;
  - tester notes need an explicit send.
- Trust:
  - no agent or import can create a `verified` memory;
  - suggestions never reach briefings until a person approves them;
  - policy changes are refused over MCP.
- Every change is an event with actor and time, and nothing is deleted.
- **New:** suggestions are checked for secrets before they are stored (the same
  patterns the history scan used, such as AWS keys, private keys and tokens), and
  rejected with a message if found. An agent could otherwise copy a credential from
  code into a memory that is exported and shared.
- **New:** evidence that points at a file outside the project is refused, as anchors
  are today.
- **New:** imported or observed knowledge keeps `SourceType.SYSTEM` and is labelled as
  such in briefings, so a person can always tell who wrote what.

## 6. Phase 2 validation experiments

These are small, with testers, and need no dashboards. Each needs `--allow-writes`, or
the change it proposes, on the tester's setup.

| # | Question | Protocol | Measure |
|---|---|---|---|
| E1 | Does BitRoot capture a useful discovery? | Tester works normally for a week with suggestions on; then reviews the queue | Suggestions per session; share approved; share rejected and why; evidence coverage (share with anchors or commits) |
| E2 | Is it retrieved later? | For each approved memory, the next task touching its code | Was it in the briefing? (The briefing log, `bitroot history`, already records this) |
| E3 | Does Codex reuse Claude Code's knowledge? | A tester with both agents: record in one, work in the other | Same as E2, by agent (the history labels the agent) |
| E4 | Less repeated investigation? | Paired tasks: the same follow-up task with memory on and with `BITROOT_HOOK=off` | Read, Grep and Glob calls and input tokens (`/cost`); time; tester's sense of it |
| E5 | Better correctness? | The tester's own judgement on E4's pairs, plus any checked rules | Rules broken; rework |
| E6 | Stale or wrong knowledge detected? | Count `needs_review` flags raised over the week, and what the tester did | Stale-memory rate; correction rate (supersede or retract); flags that were false alarms |
| E7 | Trust and usefulness | Two questions on the quick form: "Did a memory save you time this week?" and "Did a memory mislead you?" | Yes / no, with a free-text example |

In-house, before testers: a **multi-session evaluation** (the token audit's
opportunity #5). Task 2 needs a decision or discovery from task 1, comparing memory
carried over against not. It runs with Claude Code first, then Codex for the
cross-agent case. It is pre-registered like `IMPORT_PLAN.md` and measures relevance,
reuse, task quality and total tokens. **No result exists yet.** The draft plan is
`scripts/real_eval/MEMORY_PLAN.md`.

## 7. Phase 3 implementation roadmap

In order. Each step is small, measured, and reversible:

1. **Suggestions on by default** (ADR). Split the write tools:
   - `record_engineering_memory` is offered by default;
   - `refresh_index` stays behind `--allow-writes`.

   Review stays the default policy, so nothing becomes a memory without a person.
2. **Capture prompt.** One line in the server instructions and the first briefing:
   "If you find a non-obvious cause, constraint or workflow, suggest it with evidence."
   Measured by E1 and the multi-session evaluation (suggestion rate and quality),
   because it costs tokens on every turn.
3. **Review nudge:** "N suggestions wait for review" in `bitroot memory list`, `bitroot
   doctor` and the start-of-session briefing **for the person** (the hook output is
   seen by the agent; the CLI is seen by the person). There is no dashboard; the
   existing `bitroot serve` page lists them.
4. **Typed evidence** (ADR, one migration).
5. **Observed knowledge from build files and fix commits** (ADR), as pending
   suggestions.
6. **After-edit freshness:** `analyze_change_impact` already lists memories to
   re-check. Add the same list to the hook's next briefing when the agent edited
   anchored code ("2 rules about code you changed may need updating").
7. **Secret check on suggestions.**

## 8. ADR proposals

| ADR | Decision |
|---|---|
| 0059 or next | Offer the suggestion tool by default; keep index writes opt-in |
| next | Typed evidence on memories (data model and migration) |
| next | Observed knowledge from build files and commits, always as suggestions |
| next | Multi-session evaluation plan (pre-registered), shared with the token audit's #5 |

The capture prompt, the review nudge and the secret check are small enough for
implementation notes in the ADRs above. No ADR is needed for anything that does not
change the architecture or the trust model.

## 9. Testing strategy

- **Unit:** confidence caps, evidence validation, the secret check, policy refusal
  over MCP. Extend `tests/test_memory*.py` and `test_memory_review.py`.
- **Cross-agent:** extend `tests/test_cross_agent.py`. An agent suggests over default
  setup arguments, a person approves, and the other agent's briefing shows it.
- **Trust regression:** no path (MCP, import, observed) creates `verified` or skips
  review under the default policy. One test per path.
- **Offline retrieval:** a held-out set of discovery memories (bugs and fixes, not
  rules), scored like `recall_eval.py`.
- **Live:** the multi-session evaluation, then E1 to E7 with testers.

## 10. Risks, trade-offs and priorities

- **Noise.** Agents may suggest trivia or unsupported claims, and a long review queue
  gets ignored. Mitigations: required evidence, review by default, E1's
  approval rate as the gate, and rate limits per session if needed.
- **Token cost.** A capture prompt and a larger tool set cost tokens on every turn,
  which works against ADR 0057. Measure the suggestion tool's definition size: it is
  one tool, about 300 tokens (an estimate).
- **False staleness.** Hash changes flag memories on trivial edits. Measure the
  false-alarm rate in E6 before making flags louder.
- **Trust failure.** One wrong "verified" memory hurts more than ten missing ones. The
  existing rule that only people verify must stay absolute.
- **Distraction from Phase 2.** Steps 1 to 3 are small and directly testable with
  testers. Steps 4 to 7 wait for E1 and the multi-session results.

**Priority:**

1. Suggestions on by default.
2. Capture prompt.
3. Review nudge.
4. Multi-session evaluation.
5. Run E1 to E7 with testers.

Only then: evidence, observed knowledge, after-edit freshness and the secret check
(the secret check moves up if suggestions are on by default before it ships).

## 11. Memory metrics (added after review)

BitRoot is described as *persistent, evidence-backed engineering memory*, not as
fully self-learning. Its promise: every task teaches BitRoot something useful. These
metrics test that promise:

- **Precision**: share of briefed memories that were relevant to the task.
- **Recall**: share of relevant memories that were briefed.
- **Evidence coverage**: share of active memories with provenance and a live anchor.
- **Stale-memory rate**: share of active memories whose anchors changed or vanished.
- **Cross-session reuse**: memories learned in one session and used in a later one.
- **Cross-agent reuse**: memories learned through one agent and used by another.
- **Rediscovery reduction**: fewer exploration steps on a related later task.
- **Correction rate**: share of memories later superseded or retracted.
- **Task quality**: tests and rule adherence on the later task.
- **Net token savings**: tokens saved on later tasks minus capture and briefing cost.
- **Knowledge Reuse Rate** = useful memories reused in later tasks ÷ total eligible
  active memories × 100.

The key Phase 2 evidence is two related tasks in separate sessions: the second should
reuse what the first taught.
