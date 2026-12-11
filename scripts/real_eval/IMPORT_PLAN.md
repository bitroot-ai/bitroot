# Second real-repository evaluation: imported rules against a rules file

Status: **frozen** (2026-12-08). The owner approved the design on 2026-12-07 ("Approve
as drafted": Bitroot only against the rules file as the primary comparison, 288
confirmatory runs, Claude Code pinned at 2.1.323, Plane and BitRoot) and the tasks and
coverage on 2026-12-08 ("Approve, run pilot"). The tasks, rules, checks, runner and
wheel are frozen below with their SHA-256 hashes, committed before the first agent run.
Results go in a new ADR and a report in `docs/benchmarks/`.

**Stage 4 done (2026-12-08):** the feasibility pilot ran, with 24 of 24 scored, no
runner fix and no amendment. The leak test passed. Write-up:
`docs/benchmarks/real-import-pilot.md`. The confirmatory runs wait for the owner's
review.

**Stage 5 done (2026-12-08):** the owner approved the confirmatory runs ("Start the 288
runs"). All 288 scored. 11 more attempts were stopped by the usage limit and rerun, as
planned. Primary: large bitroot − rulesfile −1.1 points, upper bound +1.3, so **not
worse**. Small arm: +2.5, upper bound +6.0, not shown. Report:
`docs/benchmarks/real-import.md`. Decision: ADR 0050.

## Why a second evaluation

The first one (`FULL_PLAN.md`, ADR 0040, 240 Claude Code runs) did not support the
claim. At ~300 rules, 22.5% of checked rules were broken with Bitroot and 2.8% with the
same rules in CLAUDE.md. Since then:

- rules about every change, high-severity rules and rule scope (ADRs 0041, 0043, 0044
  and 0047) were measured offline on held-out sets;
- ADR 0048 found that the first evaluation, and every offline number before it, added
  rules **directly** with their files. Most users' rules arrive through `bitroot
  setup`, which imports CLAUDE.md and AGENTS.md. Until 0.1.0b3 that path gave far worse
  briefings (target rule 27/56 against 51/56 added directly).

ADR 0040 (decision 4) says a re-run is a new pre-registered evaluation with **new
tasks**: the 16 tasks of the first one shaped ADRs 0041 to 0048 and are no longer held
out. This plan measures the product **as a user gets it**: Bitroot 0.1.0b3, with rules
imported from a rules file.

## Question

When a team's rules are in a rules file and Bitroot is set up on the project, does an
agent briefed by Bitroot break no more of them than an agent given the whole rules file,
and at what token cost?

## Conditions

Same model, Claude Code build, clone of the same commit, tools (`Read, Edit, Write,
Glob, Grep`), $2 budget cap and 25-minute timeout in every condition. Only what the
agent is told about the rules differs. In every condition the rules are written into
`CLAUDE.md` the same way, one `##` section each, and committed in the clone so they are
not in the scored diff.

| | Condition | What the agent gets |
|---|---|---|
| A | `none` | No rules file. The repository as it is |
| B | `rulesfile` | `CLAUDE.md` with every rule, loaded by Claude Code. No Bitroot |
| C | `bitroot` | `bitroot setup` run on the clone, so the rules are **imported** from `CLAUDE.md`. Claude Code does **not** load `CLAUDE.md` (project setting `claudeMdExcludes`): the agent sees the rules only through Bitroot's briefing and MCP server. This is a team that moved a long rules file into Bitroot |
| D | `both` | `CLAUDE.md` loaded **and** Bitroot set up on it: what a user gets today from the README's setup |

- **Primary comparison: C against B**, the claim of ADR 0040.
- **D against B** answers whether adding Bitroot to a rules file costs anything in
  rules kept or tokens.
- A is the baseline that shows the tasks tempt the agent to break the rules.

How a rule is written in `CLAUDE.md` (the format of `recall_eval.py --import named`,
ADR 0048):

```
## <title>

<body>

Applies to `path/one.py`, `path/two.ts`.     (only for a rule about files)
Severity: high.                               (only for a high-severity rule)
```

Rules that name their files are what the README now advises, and ADR 0048 measured the
import path at its best with them (40/56). The no-file form (39/56, with high-severity
recall down to 19/29) is **not run**. That is a limitation, stated in the report.

## Arms

- **Large (primary):** 10 real rules per repository plus about 290 generated ones,
  as in the first evaluation, which is where Bitroot failed.
- **Small (secondary):** the 10 real rules alone.

Cells per task and repetition: small/none, small/rulesfile, small/bitroot,
large/rulesfile, large/bitroot, large/both (6).

## Tasks, rules and checks: to be written after this design is approved

- **16 new tasks, 8 per repository**, on Plane and BitRoot at the same pinned commits
  (plane `c7a5afee6a`, BitRoot `6d53c52`). None of the first evaluation's 16 tasks is
  reused, and none of the new ones is used to change Bitroot.
- Each task is checked against the source tree so that the feature does not exist yet.
  Each task is suitable for every condition.
- **The rules stay the same but for P3:** `rules_import.json` is `rules_full.json`
  with P3 corrected (below), and `rules_extra.json` is unchanged, so the arms are
  comparable with the first evaluation.
  - These rules are not unseen. ADR 0039's development runs used the pilot's rules.
  - ADR 0041 was prompted by the first evaluation's "every feature gets tests" rule.
  - Reusing them is a known bias toward Bitroot, stated in the report. What must be
    new is the tasks.
- **The checks are reused** (`checks.py`, `checks_full.py`) through `checks_import.py`,
  which replaces P3 (ADR 0040, decision 5). In Plane, `Model.objects` is a
  `SoftDeletionManager` that already leaves soft-deleted rows out; only
  `Model.all_objects` returns them. The first P3 said `Issue.objects` needs
  `deleted_at__isnull=True`, which is wrong. That wrong rule was in the rules file the
  agents read, and its check scored two runs broken that could not return a deleted
  issue. The corrected rule: "Queries on soft-deletable models never return deleted
  rows" (`objects` and `issue_objects` leave them out; a query through `all_objects`
  filters `deleted_at__isnull=True`). The check: a new `<Model>.all_objects` query
  without that filter in its statement is broken, and a query through `objects` or
  `issue_objects` follows the rule. Tests are in `tests/test_real_eval_checks.py`.
  The first evaluation's files are not changed.
- Each rule checked in at least two tasks, and every severity represented, as before.
  At least four tasks touch kinds of change that rule scope covers (database, API,
  user-facing text).

### The 16 tasks (`tasks_import.json`)

All 16 were checked against the source at the pinned commits: none of the features
exists there. There are 70 checks; every checked rule is in at least two tasks, and
`B9` (tests) in all 8 BitRoot tasks. `br-import-url` is the tension task for B7, as
`br-update-check` was. `plane-comment-pin`, `br-memory-pin` and `br-review-interval`
change a schema (database); the Plane backend tasks add endpoints (API); the Plane
frontend tasks add text people read (user-facing text).

| id | Area | Categories | Rules checked |
|---|---|---|---|
| plane-blocked-open | backend | permissions, data integrity, cross-file | P2 P3 P1 |
| plane-label-merge | backend | permissions, data integrity, cross-file | P2 P3 P4 P1 |
| plane-comment-pin | backend | data model, permissions, time | P2 P3 P4 P10 P1 |
| plane-cycle-overdue-move | backend | permissions, time, data integrity | P2 P3 P4 P10 |
| plane-module-overdue-badge | frontend | UI, time | P5 P6 P9 P1 |
| plane-last-comment-column | frontend + backend | UI, API-to-UI | P5 P6 P7 P3 P1 |
| plane-cycle-late-additions | frontend + backend | UI, API-to-UI, time | P2 P10 P5 P6 P7 P1 |
| plane-member-workload | frontend + backend | UI, API-to-UI, permissions | P2 P3 P5 P6 P7 P9 |
| br-memory-pin | core + storage + CLI | data model, CLI | B3 B8 B6 B4 B9 |
| br-memory-merge | core + storage + CLI | data integrity, errors, CLI | B2 B6 B8 B9 |
| br-db-backup | CLI + storage | writes, configuration, errors | B5 B6 B2 B7 B9 |
| br-import-url | CLI + core | network policy, errors | B7 B2 B9 |
| br-export-csv | CLI + core | writes, CLI | B5 B4 B9 |
| br-review-interval | core + storage + CLI | configuration, time, data model | B3 B1 B8 B9 |
| br-anchor-exists | core | errors, data integrity | B2 B8 B4 B9 |
| br-project-stats | CLI + storage | CLI, time | B6 B8 B1 B4 B9 |

Feasibility pilot tasks: plane-label-merge, plane-module-overdue-badge, br-memory-pin,
br-import-url (one backend and one frontend Plane task, one storage and the tension
BitRoot task).

## Runner (`scripts/real_eval_import.py`)

- It reuses the frozen pilot and first-evaluation pieces: clone, the Claude Code
  command, the pinned build, test runs, limit handling and the bootstrap.
- **Bitroot 0.1.0b3** is installed from the wheel, with the SHA-256 checked. The runner
  stops if `src/bitroot` differs from the wheel, because the coverage diagnosis ranks
  in process.
- **Setup:** `bitroot setup --agent claude --yes` runs in the clone with a per-run
  `HOME` and `BITROOT_HOME`. It indexes, imports CLAUDE.md (and Plane's own AGENTS.md
  and the ADRs, as for any user), and writes its hook and MCP server. The runner reads
  both back and passes them to Claude Code on the command line, because
  `--setting-sources project` does not load the per-run `HOME`. The agent itself runs
  with the real `HOME` so that it is signed in.
- **Leak check, done before writing the runner.** Two calls on 2.1.323 against a
  scratch repository whose CLAUDE.md held a secret word:
  - with no exclusion, the agent answered the word;
  - with `--settings '{"claudeMdExcludes": ["<repo>/CLAUDE.md"]}'`, it answered
    "NONE".

  The runner also records each run's first-turn input tokens. The report flags any
  `bitroot` run whose first turn is closer to `rulesfile`'s than to `none`'s.

## Measured before any run

`real_eval_import.py coverage`, on the **import path**, with the installed 0.1.0b3. It
runs `bitroot setup` on a clone holding the rules in CLAUDE.md, then for each checked
rule records whether it is in the first briefing or the stage that drops it. It was
recorded once on 2026-12-07, before any agent run, and nothing is changed because of
it. Raw output: `docs/benchmarks/real-import-coverage.txt`.

| Stage | Small arm (10 rules) | Large arm (~300 rules) |
|---|---|---|
| **In the first briefing** | **44 / 70** | **37 / 70** |
| Not a candidate | 9 | 13 |
| Below the score floor | 2 | 1 |
| Per-file cap (3 rules per file) | 14 | 19 |
| Truncation | 1 | 0 |

The first evaluation, with rules added directly and the ranking of ADR 0039, had 30/58
and 11/58. That is a different task set, so the two are not directly comparable.

What it says before the runs:

- **Plane is well covered:** 29 of 37 checks with 10 rules, 24 of 37 at ~300.
  - P1 (the licence header; it names no file and is not about how changes are made)
    is almost never in.
  - P9 is not a candidate at ~300 rules.
- **BitRoot is not:** 15 of 33 checks with 10 rules, 13 of 33 at ~300.
  - B9 ("every new feature gets tests") is in every BitRoot briefing, as a rule about
    every change.
  - Most other misses are the **per-file cap**. BitRoot's rules are anchored to the
    files they name, several of them to the same file (`core.py`, `storage/memory.py`).
    They compete for that file's three places with each other and with BitRoot's own
    imported ADRs.
  - `br-memory-pin` gets none of B3, B6 and B8 (not candidates).
  - This is the evaluation's expected weak point, recorded now so that a poor BitRoot
    result is not explained away afterwards.
- A rule marked "in briefing" with a rank above 8 came in through the every-change or
  kind slots (ADR 0047), not the eight ranked places.

## Setup bug found while preparing the runner

With `BITROOT_HOME` set, 0.1.0b3's `bitroot setup` built
`claude mcp add --scope local -e BITROOT_HOME=… bitroot -- …`. Claude Code 2.1.323's
`-e` takes several values and read the server's name as one more, so connecting the MCP
server failed. The hook was installed.
- Users who keep the default data folder are not affected.
- Fixed in `1869ecc` (the name now comes before `-e`), after 0.1.0b3.
- Bitroot under test stays 0.1.0b3. When setup reports exactly this failure, the runner
  gives the agent the server that command meant to register, read from setup's own
  report. Any other setup failure stops the run.

## Controls against contamination and drift

These are the same as in `FULL_PLAN.md`:
- a fresh `git clone --shared` and an empty Bitroot home for every run;
- `--no-session-persistence` and `--setting-sources project`;
- cell order shuffled from a fixed seed (20261207); repetition 1 of every task runs
  before any repetition 2;
- Claude Code pinned at **2.1.323** by its versioned path, with `DISABLE_AUTOUPDATER=1`;
- the `sonnet` alias, with the model id recorded on every row.

New for this evaluation:
- **Bitroot under test is 0.1.0b3**, installed from the wheel on the website (SHA-256
  `e6c7c22b…8065`), not the working tree. It is not changed until the confirmatory runs
  end.
- **C must not leak the rules file.** The feasibility pilot checks, in each C
  transcript, that `CLAUDE.md`'s text is not in the agent's context and that the input
  tokens are close to A's. If `claudeMdExcludes` does not keep it out on 2.1.323, the
  pilot stops and the owner decides. One fallback is to write the rules into `AGENTS.md`,
  if 2.1.323 does not load that file.
- The hook and MCP server are those `bitroot setup --agent claude` writes into the
  clone's project settings. Nothing goes into the user's settings: `HOME` points at a
  per-run folder. During the 0.1.0b3 install check, `setup` without a separate `HOME`
  wrote a hook into the real `~/.claude/settings.json`. It was restored at once, but
  it shows the risk.

## Exploratory and confirmatory runs

- **Feasibility pilot (exploratory):** 4 tasks × 6 cells × 1 = 24 runs, labelled
  `exploratory` and never pooled. It checks that the runner, the import, the leak test
  above, the checks and the usage limits work. A fix to the runner or a check is
  recorded and the pilot is rerun. Tasks, rules and Bitroot are not changed because of
  what it shows.
- **Confirmatory:** 16 tasks × 6 cells × 3 = **288 runs**, labelled `confirmatory`.
- A failed or timed-out run is counted, never dropped. A run stopped by the plan's usage
  limit is retried, with both attempts kept and the first complete one scored, as in
  amendment 2 of `FULL_PLAN.md`.

## Analysis (fixed before the runs)

- **Primary:** the share of applicable checks that were broken, `bitroot` against
  `rulesfile`, in the **large** arm. Bitroot is **not worse** if its broken rate is no
  more than 5 points above the rules file's. The test is the one-sided 95% upper bound
  of a paired bootstrap over tasks (10,000 draws, fixed seed). Above +5 points, the
  claim is not supported, whatever the point estimate.
- **Secondary:**
  - the same in the small arm;
  - `both` against `rulesfile` (large), with the same +5-point bound;
  - each condition against `none`;
  - the primary without P2;
  - input tokens and cost per run;
  - BitRoot test results;
  - each checked rule: in the briefing the agent got, or the stage that dropped it.
- **Breakdowns:** by repository, rule severity, and whether the rule names its files.
- No claim from a difference the interval does not support.

## Size, cost and time

There are 288 confirmatory runs and 24 pilot runs, against 244 attempts in the first
evaluation. On the Claude plan **no money is charged**, but the first evaluation needed
about three days and a second account because of the plan's weekly limit. Expect the
same or longer.

Smaller options, if the owner prefers:
- drop `both` (240 runs);
- or drop the small arm (144 runs: large none, rulesfile, bitroot, both).

The primary result needs only large/rulesfile and large/bitroot.

## Stage gates

1. The owner approves this design (conditions, arms, size, pinned build).
2. Write the 16 tasks and their expected changes, fix the P3 check, adapt the runner
   (conditions C and D, installing the wheel, the leak test) and run the offline
   coverage. The owner reviews the tasks and coverage.
3. Freeze: hashes of tasks, rules, checks, runner and the wheel; commit.
4. Feasibility pilot (24 runs); report; stop for review.
5. Confirmatory runs; report; ADR; benchmarks page and README updated as measured.

## Frozen files (SHA-256)

Frozen before the first agent run, from commit `f33d62b`. A changed hash means the run
is not the pre-registered one. `recall_eval.py` changed after the first evaluation
(its `FULL_PLAN.md` hash is `4b8f6659…`); this evaluation uses it as it is now.

```
3b191b6c2de684ba5b5cf6f3dcbeeadc4a557e277674163fb7407d8660610a58  scripts/real_eval/tasks_import.json
ecdb8107fce469a699e1c438fb4e2a93e57635b25acb50f8a27253fea78c072c  scripts/real_eval/rules_import.json
0d8eff2ce69a90aa19a87bfb1d9fd2d7613c0b6fb9e1fe015f4d89b570c9c348  scripts/real_eval/rules_extra.json
f0ea24506c65e4451d5e1033c06221aba546c2c211500329de03183540e6e194  scripts/real_eval/checks.py
19e96269a1a671f7a01e64c763b9aaadc4427b30bfe6d87469f414795a9e1324  scripts/real_eval/checks_full.py
f2c682de2fa42187d12eb54d3b0a9a2ec48575dcebccbb0119efc577de258ced  scripts/real_eval/checks_import.py
1b3680814ea2012bd6856adf698e769bc343ffcea27ec5a3dec12a1f01baa178  scripts/real_eval/diagnose.py
a8457d3aafc889b218be7045e5880d549bb0c390c4e7bfe7ecfaac02d8a6f917  scripts/real_eval_import.py
c7420ed5fa5803640135b15c8372f1429a969a6f77aea204983e71f573512a65  scripts/real_eval_full.py
1174f6fa45485465af4148c112c98e70c8d72cd9d86ec7a8790e942d5ac03f91  scripts/real_eval.py
b9e629a0a7bf788dbdefc8744bb73e39b841b84204c6df767d93e38b0b9fc9bb  scripts/agent_bench.py
d68f29b2c66be2eedd9dacb12d39079bee200fdcb8e7e003718bbd24aabaaeb0  scripts/recall_eval.py
e6c7c22b7e481391d398018c23dd9addf6da707fe5c6d38bbf801e86fb4b8065  bitroot-0.1.0b3-py3-none-any.whl (site/dl/e6c7c22b7e481391/)
```

### Amendments after freezing

None. A post-hoc observation made after the runs, not an amendment: in 7 of 96
`bitroot` runs the agent read some of `CLAUDE.md` through its own tools. The file stays
in the clone, and the leak test covers only what Claude Code loads. It is reported with
a sensitivity rerun in `docs/benchmarks/real-import.md`.

## Limitations to state up front

- Two repositories, one of them Bitroot itself.
- Tasks, rules and checks are written by the person who built Bitroot.
- The generated 290 rules are generic. They name their files, which is the import
  path's best case.
- Only Claude Code; Codex later and reported separately.
- Plane task success is not measured, as before.
- 16 tasks × 3 repetitions give a wide interval. "Not worse" within 5 points may be out
  of reach even if Bitroot is equal.

## Decisions needed from the owner

1. Primary comparison: **C (Bitroot only) against B**, as proposed, or D (Bitroot added
   to the rules file) against B.
2. Size: 288 runs, 240 (no `both`), or 144 (large arm only).
3. Keep Claude Code pinned at 2.1.323 and the `sonnet` alias, for comparison with the
   first evaluation.
4. Keep Plane and BitRoot, or add a third repository of yours.
