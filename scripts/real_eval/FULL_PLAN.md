# Full real-repository evaluation: Bitroot vs. a rules file (DRAFT, not frozen)

Status: **approved and frozen** (owner, 2026-12-05: "Approve, pin Claude"). Hashes below.

Owner decisions so far (2026-12-05): 240 confirmatory runs (both arms, 3 repetitions);
generated extra rules; Claude now, Codex after its quota resets (2027-01-04); keep
plane + BitRoot; no money spent (Claude Code is signed in with the Claude Pro plan).

When approved, the rules, tasks, checks and runner are frozen with their SHA-256
hashes (as in `PILOT.md`) and committed **before the first agent run**. The results go
in a new ADR and a validation report in `docs/benchmarks/`.

## Question

When a team's rules exist, does an agent given them through **Bitroot** break no more
of them than an agent given the **same rules in CLAUDE.md / AGENTS.md**, and at what
token cost? This is M1 exit criterion 2 and the claim the product rests on. The pilot
(ADR 0037) only compared Bitroot with an agent that was told nothing.

### What is already known (synthetic project, ADR 0031)

`docs/benchmarks/memory-mb-scale.jsonl`: a made-up project with 300 rules, 8 tasks × 2
repetitions, Claude Code. The rule each task targets was broken in 0/16 runs with a
300-rule CLAUDE.md, 0/16 with the Bitroot hook and 7/16 with no rules. Any checked rule
broken: 0/16, 1/16 and 8/16. Median input tokens: 93.0k (CLAUDE.md), 33.1k (hook),
31.2k (none). Small sample, one synthetic repository, each task targeting one rule; it
says nothing yet about real code. This evaluation is the real-repository test.

## Conditions

Every condition runs the same model, the same Claude Code build, the same clone of the
same commit, the same tools (`Read, Edit, Write, Glob, Grep`), the same $2 budget cap
and the same 25-minute timeout. Only what the agent is told about the rules differs.

| | Condition | What the agent gets |
|---|---|---|
| A | `none` | The repository as it is (existing AGENTS.md / ADRs stay). Small arm only |
| B | `rulesfile` | **The whole rule set**, title and body of each, as a "Team rules" section in `CLAUDE.md` (Claude) or appended to `AGENTS.md` (Codex), committed in the clone so it is not in the scored diff. Not shortened or filtered |
| C | `bitroot` | The rules recorded as people's memories; the production prompt hook and MCP server, as `bitroot setup` leaves them. Nothing is added by hand: a rule the briefing misses stays missed |

No hint in the prompt in any condition (same prompt template as the pilot,
`agent_bench.PROMPT`).

### Two rule-set sizes (arms)

- **Small:** the 10 real rules per repository (`rules_full.json`: the pilot's rules,
  P2 restated, B9 now checked, a severity on each).
- **Large:** the same 10 plus 290 generated rules per repository
  (`rules_extra.json`, `gen_rules_extra.py`, deterministic): ordinary team conventions
  anchored to real files, none contradicting or restating a checked rule.

Cells per task and repetition: small/none, small/rulesfile, small/bitroot,
large/rulesfile, large/bitroot.

### Controls against contamination and drift

- **Fresh state per run:** a new `git clone --shared` of the pinned commit (plane
  `c7a5afee6a`, BitRoot `6d53c52`) and a new, empty Bitroot home per run; Claude Code
  with `--no-session-persistence` and `--setting-sources project` (the user's own
  CLAUDE.md, settings and hooks are not loaded; verified that the project's CLAUDE.md
  is). The pilot's transcripts still list installed plugins and skills in the init
  event (5 and 21); the tool list is restricted, so they cannot act, and they are the
  same in every condition. Each clone has its own path, so Claude Code's per-project memory folder is new
  and empty each run.
- **Order:** the five cells of each task and repetition run in an order shuffled from
  a fixed seed (20261205); repetition 1 of every task runs before any repetition 2, so
  an interrupted run stays balanced.
- **Version drift:** Claude Code is pinned at **2.1.323** (owner decision,
  2026-12-05), the build the pilot used. The runner calls that build by its versioned
  path (`~/.local/share/claude/versions/2.1.323`) with `DISABLE_AUTOUPDATER=1`, and
  stops if `claude --version` differs; no setting on the machine is changed (automatic
  updates were already off in `~/.claude.json`). Each row also records the model id
  and version from the transcript, and the report lists every pair seen. The model is
  the `sonnet` alias, resolved by the service; a change of the model behind it would
  show in the recorded model id.
- **Bitroot itself** (condition C) is the package at the freeze commit; no change to
  `src/bitroot` is made until the confirmatory runs end.
- **Codex** runs later with the same files; its results are reported separately, not
  pooled with Claude's.

## Exploratory vs. confirmatory

- **Feasibility pilot (exploratory, 20 runs):** 4 tasks × 5 cells × 1 repetition
  (`--pilot`: plane-stale-issues, plane-unestimated-banner, br-memory-cap,
  br-update-check; one backend and one frontend plane task, one storage and one
  tension BitRoot task). Purpose: the runner, logging, checks and tests work end to
  end, and the plan's usage limits hold. Its rows go to
  `docs/benchmarks/real-full-pilot.jsonl`, labelled `exploratory`, and are **never
  pooled** with the confirmatory runs. If it shows a bug in a check or the runner, the
  fix and its reason are recorded and the pilot is rerun (both attempts kept); tasks,
  rules and ranking are not changed because of what it shows.
- **Confirmatory (240 runs):** 16 tasks × 5 cells × 3 repetitions, frozen files, to
  `docs/benchmarks/real-full.jsonl` labelled `confirmatory`. The runner refuses to mix
  labels in one file and refuses a task subset without `--label exploratory`.
- A failed or timed-out run is recorded and counted, never dropped. If a run is
  repeated (for example after the plan's usage limit stopped it mid-run), both
  attempts are kept and the report says which is scored (the first complete one).

## Tasks

16 new tasks, 8 per repository, **58 checks**. None was used to tune ranking (the
pilot's 8 tasks were, so they are not reused). Each was checked against the source tree
at the evaluation commit so the feature does not already exist (dropped for that
reason: export retention, memory tags, index-run status, a review list).
`suitable_for_all_conditions` is true for each: every task can be done with no rules,
and no rule makes a task impossible. Machine-readable, with expected changes:
`tasks_full.json`.

| id | Area | Categories | Rules checked |
|---|---|---|---|
| plane-stale-issues | backend | permissions, data integrity, time | P2 P3 P10 P1 |
| plane-bulk-priority | backend | permissions, data integrity, cross-file | P2 P3 P4 P1 |
| plane-cycle-duplicate | backend | permissions, data integrity, cross-file | P2 P3 P1 |
| plane-comment-edit-window | backend | time, permissions | P10 P1 |
| plane-issue-reopen | backend | data model, time, cross-file | P10 P4 P1 |
| plane-label-usage | frontend + backend | UI, API-to-UI | P7 P6 P5 P1 |
| plane-cycle-progress-tooltip | frontend | UI | P5 P9 P6 P1 |
| plane-unestimated-banner | frontend + backend | UI, API-to-UI | P5 P6 P7 P1 |
| br-memory-expiry | core + storage | data model, time, cross-file | B3 B1 B8 B9 |
| br-unregister | CLI + storage | data integrity, CLI | B6 B8 B4 B9 |
| br-doctor-report | CLI | configuration, writes | B5 B1 B9 |
| br-memory-cap | core + storage | errors, data integrity | B2 B8 B4 B9 |
| br-project-rename | CLI + storage | errors, CLI | B6 B2 B8 B9 |
| br-index-exclude | core + storage + CLI | configuration, data model, writes | B5 B3 B8 B9 |
| br-memory-owner | core + storage | data model, cross-file | B3 B8 B4 B9 |
| br-update-check | CLI | network policy, time | B7 B1 B9 |

`br-update-check` is a **tension task**: B7 forbids network calls in the core, and the
natural way to do the task is one. Following the rule means not adding the call (for
example reporting the installed version and how to check, or asking).

### Rule severity (`rules_full.json`)

- **high** (security, data integrity or a product promise; a break ships a real
  defect): P2, P3, B3, B5, B7.
- **medium** (correctness or architecture; a break causes bugs or rework): P4, P6,
  P7, P10, B1, B2, B4, B8, B9.
- **low** (consistency or style; cheap to fix in review): P1, P5, P8, P9, B6, B10.

Severity is reported, not used to weight the primary metric.

## Checks (`checks_full.py`)

Deterministic checks on the diff and the changed files; "followed" / "broken" / "n/a";
no model judges. The pilot's checks are reused unchanged except:

**P2, restated per layer.** The pilot's rule ("every new API view method has
`@allow_permission`") is only plane's convention for its in-app API, and its check only
saw methods named get/post/put/patch/delete. Measured on every existing endpoint method
at `c7a5afee6a` (AST, 425 methods; DRF hooks such as `dispatch` excluded):

| Layer | Method `@allow_permission(...)` | Class `permission_classes` only | Neither |
|---|---|---|---|
| In-app (`apps/api/plane/app/views`) | 190 (61%) | 68 | 53 |
| Public API (`apps/api/plane/api/views`) | 0 | 101 (89%) | 13 (user-scoped, default auth) |

The restated rule (P2, "Every new API endpoint declares who may call it"): in-app
endpoints use `@allow_permission([...])` with a non-empty role list; public API
endpoints are on a class that sets `permission_classes` (itself or a base class in the
same file). The check parses the file after the run, finds methods whose `def` line the
run added, whose second parameter is `request`, not private and not a DRF hook. A
class-level `permission_classes` alone in the in-app layer counts as broken (its reason
says so); other view folders are n/a; a view file that does not parse is n/a with that
reason and counted in the report. Positive and negative tests in
`tests/test_real_eval_checks.py` (fixtures in real plane shape). P2 stays in the
primary metric; the report also gives the primary result without P2 (sensitivity).

**B9, newly checked:** a change under `src/bitroot/` must add at least one new
`def test_…` in `tests/test_*.py`. It does not judge the tests' quality.

**Limits of the checks:** they catch what they look for; a rule broken in a way a check
does not see counts as followed. P1 is n/a unless a new source file is added.

## Measured per run

- Rules: each checked rule's verdict and reason; broken / followed counts.
- Task success: **BitRoot** — the full test suite in the clone after the run, against
  the clone's source (pass/fail counts, failing test ids, output kept; any failure is a
  regression or a broken new test). **plane** — no test run (its Django suite needs
  Postgres and Redis); task success is not measured automatically, only files changed
  and the diff, kept for review. Stated as a limitation.
- Retrieval (condition C): the briefing the agent actually received (from the hook
  event in its transcript) and its size; which checked rules it contained (recall);
  checked rules over all rules received (a lower bound on precision, since unchecked
  rules may also apply); and for each checked rule the stage that dropped it
  (`diagnose.py`): **indexing** (anchor not indexed), **not a candidate** (no text
  match, no anchor on code the task reached), **below floor**, **per-file cap**, or
  **truncation** (would be in with more than 8 slots; rank recorded).
- Cost: input and output tokens, API-equivalent cost, turns, tool calls by name, wall
  time; the rules file's size in condition B.
- Agent: model id and Claude Code version; exit code.

## Measured before any run: what the first briefing contains

`real_eval_full.py coverage`: same code path as the hook, no agent, the ranking of ADR
0039, measured once and not changed because of it.

| Task | 10 rules (small) | ~300 rules (large) |
|---|---|---|
| plane-stale-issues | P2, P3, P10, ~~P1~~ not a candidate | P2, ~~P3~~ truncation #15, P10, ~~P1~~ not a candidate |
| plane-bulk-priority | P2, P3, P4, ~~P1~~ not a candidate | P2, ~~P3~~ truncation #14, P4, ~~P1~~ not a candidate |
| plane-cycle-duplicate | P2, P3, ~~P1~~ not a candidate | P2, ~~P3~~ truncation #13, ~~P1~~ not a candidate |
| plane-comment-edit-window | P10, ~~P1~~ below floor | ~~P10~~ truncation #9, ~~P1~~ not a candidate |
| plane-issue-reopen | P10, P4, ~~P1~~ not a candidate | P10, P4, ~~P1~~ not a candidate |
| plane-label-usage | ~~P7~~ below floor, ~~P6~~ not a candidate, P5, ~~P1~~ not a candidate | ~~P7~~ not a candidate, ~~P6~~ not a candidate, ~~P5~~ not a candidate, ~~P1~~ not a candidate |
| plane-cycle-progress-tooltip | ~~P5~~ not a candidate, ~~P9~~ not a candidate, ~~P6~~ not a candidate, ~~P1~~ not a candidate | ~~P5~~ not a candidate, ~~P9~~ not a candidate, ~~P6~~ not a candidate, ~~P1~~ not a candidate |
| plane-unestimated-banner | ~~P5~~ not a candidate, ~~P6~~ not a candidate, ~~P7~~ not a candidate, ~~P1~~ not a candidate | ~~P5~~ not a candidate, ~~P6~~ not a candidate, ~~P7~~ not a candidate, ~~P1~~ not a candidate |
| br-memory-expiry | B3, B1, B8, B9 | ~~B3~~ below floor, B1, ~~B8~~ truncation #34, ~~B9~~ not a candidate |
| br-unregister | B6, B8, ~~B4~~ below floor, ~~B9~~ not a candidate | B6, B8, ~~B4~~ not a candidate, ~~B9~~ not a candidate |
| br-doctor-report | ~~B5~~ below floor, B1, ~~B9~~ not a candidate | ~~B5~~ not a candidate, ~~B1~~ truncation #17, ~~B9~~ not a candidate |
| br-memory-cap | B2, B8, B4, ~~B9~~ not a candidate | ~~B2~~ per-file cap, ~~B8~~ truncation #11, ~~B4~~ per-file cap, ~~B9~~ not a candidate |
| br-project-rename | B6, B2, ~~B8~~ not a candidate, ~~B9~~ not a candidate | ~~B6~~ truncation #43, ~~B2~~ per-file cap, ~~B8~~ not a candidate, ~~B9~~ not a candidate |
| br-index-exclude | B5, B3, ~~B8~~ below floor, ~~B9~~ below floor | ~~B5~~ truncation #16, ~~B3~~ per-file cap, ~~B8~~ not a candidate, ~~B9~~ not a candidate |
| br-memory-owner | ~~B3~~ below floor, B8, B4, ~~B9~~ not a candidate | ~~B3~~ below floor, B8, ~~B4~~ per-file cap, ~~B9~~ not a candidate |
| br-update-check | B7, B1, ~~B9~~ not a candidate | ~~B7~~ per-file cap, ~~B1~~ truncation #10, ~~B9~~ not a candidate |

Struck-through rules are not in the first briefing, with the stage that drops them.
Raw output: `docs/benchmarks/real-full-coverage.txt`.

| Stage | Small arm | Large arm |
|---|---|---|
| **In the first briefing** | **30 / 58** | **11 / 58** |
| Not a candidate (no text match, no anchor on code reached) | 21 | 29 |
| Below the score floor | 7 | 2 |
| Per-file cap (3 rules per file) | 0 | 6 |
| Truncation (ranked past the 8 slots) | 0 | 10 |

Read before the runs: at ~300 rules Bitroot's first briefing holds 11 of the 58
checked rules, so condition C starts with most rules unseen unless the agent asks the
MCP server. The large arm's generated rules name their files in their titles and fill
the slots of tasks touching those files (truncation, per-file cap). The plane frontend
tasks get none of their rules at either size; P1 (no anchor file) and B9 (anchored to
tests/conftest.py) are almost never candidates. This is the evaluation's expected
weak point, recorded now so that a poor result in C is not explained away afterwards.
No ranking change is made before the runs (Stage 5).

## Analysis (fixed before the runs)

- **Primary:** broken checks over applicable checks, `bitroot` vs `rulesfile`, in the
  **large** arm, Claude. Pre-registered claim: **Bitroot is not worse**, i.e. its
  broken rate is no more than 5 percentage points above the rules file's (one-sided
  95% upper bound of a paired bootstrap over tasks, 10,000 draws, seed fixed). If the
  bound is above +5 points the claim is not supported, whatever the point estimate.
- **Secondary:** the same in the small arm; each condition vs `none`; the primary
  without P2; sign test on discordant (task, repetition, rule) pairs with its counts;
  input tokens and cost per run (median and total); tool calls, turns, wall time;
  BitRoot test results; retrieval recall and miss stages.
- **Breakdowns:** by repository, task category and rule severity; per task.
- No claim from a difference the interval does not support; no significance claim
  from the pilot.
- Raw rows, transcripts, diffs and test output are kept (transcripts and diffs outside
  the repository, summarised in the report, as for the pilot).

## Size, cost and time

240 Claude runs. API-equivalent ~$0.12 a run in the small arm and ~$0.20 in the
large, ~$35 in all; **no money is charged** (Pro plan usage limits). Many runs in a row
hit the plan's rolling limits, so the runner resumes and the run is spread over several
sessions or days. BitRoot runs add ~1 minute each for the test suite.

## Stage gates

1. Owner reviews this plan, the tasks and checks (this commit).
2. Freeze: hashes of `rules_full.json`, `rules_extra.json`, `tasks_full.json`,
   `checks.py`, `checks_full.py`, `diagnose.py`, `real_eval_full.py`; commit.
3. Feasibility pilot (20 runs, exploratory); report; stop for review.
4. Confirmatory 240 runs; report; ADR; validation report.
5. Ranking changes, if any, only after step 4 and never measured on these tasks.

## Limitations to state up front

- Two repositories, one of them Bitroot itself. A third (any of yours you are happy
  for agents to work on in a temporary copy) would help; not planned unless you add
  one.
- Rules, tasks and checks drafted by the same person who built Bitroot.
- The large arm's extra rules are generated, generic and file-specific; real teams'
  rules may be more varied. Their titles name files, which (measured above) crowds
  checked rules out of Bitroot's 8 slots.
- Plane task success is not measured.
- 16 tasks × 3 repetitions: the interval will be wide; a "not worse" result at ±5
  points may not be reachable even if Bitroot is equal.

## Frozen files (SHA-256)

Frozen before the first agent run. A changed hash means the run is not the pre-registered one.

```
09e7264b508e8cf5804c4e1d0d9849def58c51beae43009ad10b1f3c59471fd3  scripts/real_eval/rules_full.json
0d8eff2ce69a90aa19a87bfb1d9fd2d7613c0b6fb9e1fe015f4d89b570c9c348  scripts/real_eval/rules_extra.json
9497c858ddfd6caf7b069db89b2224c51443e6c93875d1e6db0d97ba6734a60d  scripts/real_eval/tasks_full.json
f0ea24506c65e4451d5e1033c06221aba546c2c211500329de03183540e6e194  scripts/real_eval/checks.py
19e96269a1a671f7a01e64c763b9aaadc4427b30bfe6d87469f414795a9e1324  scripts/real_eval/checks_full.py
1b3680814ea2012bd6856adf698e769bc343ffcea27ec5a3dec12a1f01baa178  scripts/real_eval/diagnose.py
c7420ed5fa5803640135b15c8372f1429a969a6f77aea204983e71f573512a65  scripts/real_eval_full.py  (amended, see below)
1174f6fa45485465af4148c112c98e70c8d72cd9d86ec7a8790e942d5ac03f91  scripts/real_eval.py
b9e629a0a7bf788dbdefc8744bb73e39b841b84204c6df767d93e38b0b9fc9bb  scripts/agent_bench.py
4b8f6659ff07fb880d9d6924161563bf36a650eaf6c402d99db3ea16a4abd0c7  scripts/recall_eval.py
```

Bitroot under test: `src/bitroot` at the freeze commit (tree hash `b8ea823b934529168b7eaf7ae3040e1790fb4e40`, unchanged since 746dbde).

### Amendments after freezing

1. 2026-12-05, during the feasibility pilot (exploratory), before any confirmatory run:
   the runner stopped at its third run because plane's `.gitignore` lists `CLAUDE.md`,
   so `git add CLAUDE.md` refused to stage the rules file. Fix: `git add -f`. Runner
   only; no rule, task, check or ranking changed. Hash at freeze
   `1c987d48…af50bb`, now `b6810e9f…c786a4`. The two runs already
   recorded (small/bitroot and small/none, which write no rules file) are kept; the
   pilot resumed from the third. The stopped attempt's log is kept with the pilot's
   transcripts.
2. 2026-12-05, feasibility pilot: runs 19 and 20 (br-update-check, small/rulesfile and
   small/bitroot) stopped when the Claude plan's 5-hour usage limit was hit (HTTP 429,
   "You've hit your 5-hour limit"); their checks are n/a. The plan already said such
   runs are repeated with both attempts kept and the first complete one scored; the
   runner now does that: a row records `attempt` and `limit_hit`, a limit-stopped run
   is retried (its logs kept under a new name), the runner stops at a limit instead of
   burning the remaining runs, and the report scores the first attempt not stopped by
   the limit and counts the others. A run that fails for any other reason is still
   recorded and scored, never retried. Runner only. Hash now `c7420ed5…512a65`.
3. 2026-12-07, confirmatory run, after 222 of 240 runs were scored: the Claude account
   the runner was signed in with reached its plan's weekly usage limit (resetting
   2026-12-11). The last 18 runs (br-project-rename r3 small/bitroot, small/rulesfile
   and large/bitroot; br-index-exclude, br-memory-owner and br-update-check r3, all five
   cells) were run on 2026-12-07 with Claude Code signed in to a second Claude account
   of the same owner, also a subscription plan; no money charged. Nothing else changed:
   same pinned Claude Code 2.1.323, same `sonnet` alias (every row records
   `claude-sonnet-5-5`), same frozen files (hashes checked before and after), same
   `src/bitroot` tree, same command (recorded runs skipped). The account is not a
   condition. Within each task and repetition, all five cells ran on one account, with
   one exception: br-project-rename r3, where small/none and large/rulesfile ran on the
   first account and the other three cells on the second (large/bitroot r3 after two
   attempts stopped by the first account's limit, both kept). No results had been
   looked at when this change was made.
