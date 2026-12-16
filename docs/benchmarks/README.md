# Recorded benchmark results

Raw per-run rows from the memory benchmark (`scripts/memory_bench.py`). It uses only
the synthetic `shopcore` fixture, so the rows contain no private code. One JSON
object per run: condition, repetition, cost, tokens, files edited, and each rule's
result (`kept`, `broken`, `n/a`).

| File | What | ADR | Reproduce |
|---|---|---|---|
| `memory-mb-full.jsonl` | 20 rules, conditions none, docs, claude_md, bitroot, forced, hook (full briefing); 2 reps | 0027, 0030 | `memory_bench.py run --work DIR --reps 2` |
| `memory-mb-compact.jsonl` | same, plus hook and hook_only with the smaller briefing (the other conditions are copied from mb-full) | 0030 | `... --conditions hook,hook_only` |
| `memory-mb-scale.jsonl` | 300 rules, conditions none, claude_md, hook; 2 reps | 0031 | `... --variant scale --conditions none,claude_md,hook --reps 2` |

| `recall-holdout-small.jsonl` | held-out recall set (clinicbook), 38 rules: every task's first hook briefing in full, rules shown, target hit, false positives | 0035 | `recall_eval.py run --suite scripts/recall_holdout --variant small --out FILE` |
| `recall-holdout-scale.jsonl` | same with 294 rules | 0035 | `... --variant scale --out FILE` |
| `recall-holdout2-small.jsonl` | second held-out recall set (newsdesk), 38 rules | 0036 | `recall_eval.py run --suite scripts/recall_holdout2 --variant small --out FILE` |
| `recall-holdout2-scale.jsonl` | same with 294 rules | 0036 | `... --variant scale --out FILE` |
| `recall-holdout3-small.jsonl` | third held-out recall set (parceldepot), 38 rules | 0039 | `recall_eval.py run --suite scripts/recall_holdout3 --variant small --out FILE` |
| `recall-holdout3-scale.jsonl` | same with 294 rules | 0039 | `... --variant scale --out FILE` |
| `recall-holdout3-{small,scale}-before0039.jsonl` | the same set with the ranking before ADR 0039, run afterwards as a comparison (not pre-registered) | 0039 | constants patched in, see ADR 0039 |
| `recall-holdout4-{small,scale}-baseline.jsonl` | fourth held-out recall set (gymbook), 38 and 294 rules, six process rules; recorded before any change for ADR 0041 | 0041 | `recall_eval.py run --suite scripts/recall_holdout4 --variant small --out FILE`; process recall `scripts/recall_holdout4/process_recall.py FILE` |
| `recall-holdout4-{small,scale}.jsonl` | same set after ADR 0041 (pre-registered): process-rule recall 22/34 at scale (was 1/34), `p-tests` 7/8 (was 0/8), target 6/8 (was 3/8) | 0041 | as above |
| `recall-holdout{,2,3}-scale-adr0041.jsonl` | the three earlier sets at 294 rules after ADR 0041, as regression checks (development sets): 8/8, 5/8, 7/8 | 0041 | `... --variant scale --out FILE` |
| `recall-holdout5-{small,scale}-baseline.jsonl` | fifth held-out recall set (dispensary), 40 and 320 rules, ten high-severity rules on crowded files; recorded before any change for ADR 0043 | 0043 | `recall_eval.py run --suite scripts/recall_holdout5 --variant small --out FILE`; `scripts/recall_holdout5/high_recall.py FILE` |
| `recall-holdout5-{small,scale}.jsonl` | same set after ADR 0043 (pre-registered): high-severity recall 11/14 at scale (was 9/14; bar 13/14, **not met**), target 8/8 (was 7/8) | 0043 | as above |
| `recall-holdout{,2,3,4}-scale-adr0043.jsonl` | the four earlier sets at scale after ADR 0043, as regression checks: unchanged (8/8, 5/8, 7/8, 6/8) | 0043 | `... --variant scale --out FILE` |
| `recall-holdout6-{small,scale}-baseline.jsonl` | sixth held-out recall set (paydesk), 40 and 320 rules, eleven high-severity rules on code tasks reach; recorded before any change for ADR 0044 | 0044 | `recall_eval.py run --suite scripts/recall_holdout6 --variant small --out FILE`; `scripts/recall_holdout6/high_recall.py FILE` |
| `recall-holdout6-{small,scale}.jsonl` | same set after ADR 0044 (pre-registered): high-severity recall 10/12 at scale (was 9/12; bar 11/12, **not met**), target 8/8, false positives 57 of 95 shown (was 43 of 79) | 0044 | as above |
| `recall-holdout{,2,3,4,5}-scale-adr0044.jsonl` | the five earlier sets at scale after ADR 0044, as regression checks: first four unchanged; fifth (development) high-severity 14/14, false positives 68 of 116 | 0044 | `... --variant scale --out FILE` |
| `embedding-probe-adr0046.jsonl` | the six recall sets (development) at scale with task-rule similarity from `BAAI/bge-small-en-v1.5` added to the ranking in 20 ways, plus the current ranking: no variant beats it (target 42/48, applicable 149/209); not adopted | 0046 | `FASTEMBED_CACHE_PATH=~/.cache/bitroot-embed uv run --with fastembed python scripts/embedding_probe.py sims --out SIMS`; `uv run python scripts/embedding_probe.py grid --sims SIMS --out FILE` |
| `recall-holdout7-{small,scale}-baseline.jsonl` | seventh held-out recall set (boxoffice), 40 and 297 rules: rules about every change, about one kind of change, high-severity; recorded before any change for ADR 0047 | 0047 | `recall_eval.py run --suite scripts/recall_holdout7 --variant small --out FILE`; `scripts/recall_holdout7/measure.py FILE` |
| `recall-holdout7-{small,scale}.jsonl` | same set after ADR 0047 (pre-registered): at scale every-change rules 32/32 (was 17/32), high-severity 3/3, target 7/8 (was 5/8), one kind of change 5/8 (was 2/8; bar 6/8, **not met**), false positives 49 of 107 shown (was 55 of 94) | 0047 | as above |
| `recall-holdout{,2,3,4,5,6}-scale-adr0047.jsonl` | the six earlier sets (development) at scale after ADR 0047: target 44/48 (was 42/48), every-change rules 66/66 (was 54/66), false positives 343 of 565 shown (was 322 of 522) | 0047 | `... --variant scale --out FILE` |
| `recall-import-{named,bare}-scale-{0.1.0b2,adr0047,adr0048}.jsonl` | the seven recall sets (development) at scale through `bitroot setup`'s import instead of rules added directly: rules written into CLAUDE.md, one section each; `named` sections say which file they apply to, `bare` name none. ADR 0048: target 40/56 named, 39/56 bare (0.1.0b2: 27, 28); every-change rules 98/98 named, 77/98 bare (0.1.0b2: 0/98); high-severity 27/29 named, 19/29 bare (0.1.0b2: 25, 24) | 0048 | `recall_eval.py run --suite DIR --variant scale --import named --out FILE`; `scripts/import_recall.py` combines and reports |
| `recall-holdout8-{small,scale}-import-named-baseline.jsonl`, `recall-holdout8-{small,scale}-import-named.jsonl` | eighth held-out recall set (nursery), 14 rules through CLAUDE.md, scale adds 40 imported ADRs; targets implied by the task, not named. Before ADR 0066: small 5/8, scale 4/8. After: 5/8, 5/8 (bar 6/8, **not met**) | 0066 | `recall_eval.py run --suite scripts/recall_holdout8 --variant scale --import named --out FILE` |
| `recall-holdout{,2..7}-scale-adr0066.jsonl`, `recall-import-{named,bare}-scale-adr0066.jsonl` | regression checks after ADR 0066: target hits unchanged on all seven sets (8,5,7,8,8,8,7) and on the seventh set through import (6,6) | 0066 | as above |
| `recall-holdout9-{small,scale}-import-named-baseline.jsonl`, `recall-holdout9-{small,scale}-import-named.jsonl` | ninth held-out recall set (bikes), 14 rules through CLAUDE.md, scale adds 40 ADRs; targets implied by the task. Before ADR 0067: small 2/8, scale 2/8. After: 3/8, 2/8 (bar 6/8, **not met**) | 0067 | `recall_eval.py run --suite scripts/recall_holdout9 --variant scale --import named --out FILE` |
| `recall-holdout{,2..7}-scale-adr0067.jsonl`, `recall-import-{named,bare}-scale-adr0067.jsonl`, `recall-holdout8-{small,scale}-import-named-adr0067.jsonl` | regression checks after ADR 0067: sets 1–7 unchanged (8,5,7,8,8,8,7), set 7 import (6,6); set 8 (development) 8/8 small, 7/8 scale | 0067 | as above |
| `real-import-coverage.txt` | second real-repository evaluation (`scripts/real_eval/IMPORT_PLAN.md`), before any run: for each of its 70 checks, whether Bitroot 0.1.0b3 puts the rule in the first briefing on the import path, or the stage that drops it: 44/70 at 10 rules, 37/70 at ~300 (BitRoot tasks mostly lose to the per-file cap) | IMPORT_PLAN | `DIR/tool/bitroot/bin/python scripts/real_eval_import.py coverage --work DIR` |
| `recall-dev-0039.txt` | development runs behind ADR 0039: shopcore, clinic, newsdesk and the pilot's rules, four ranking variants fixed beforehand. Development sets, not held out | 0039 | scratch loop over `recall_eval.py` (described in the file) |
| `real-pilot.jsonl` | real-repository pilot: plane and BitRoot, Claude Code (16 runs) and Codex (4, stopped by its usage limit), rule checks per run; diffs and transcripts in `real-pilot/` | 0037 | `real_eval.py run --work DIR --out FILE` |
| `real-import-pilot.jsonl` | second evaluation, feasibility pilot (exploratory): 4 tasks × 6 cells × 1, Claude Code 2.1.323, Bitroot 0.1.0b3 from the frozen wheel. 24 of 24 scored, no runner fix, leak test passed. Write-up `real-import-pilot.md`; report, diffs, test output, runner log and transcripts in `real-import-pilot/` | IMPORT_PLAN | `DIR/tool/bitroot/bin/python scripts/real_eval_import.py run --pilot --work DIR --out FILE` |
| `real-import.jsonl` | second evaluation, confirmatory (pre-registered): 16 tasks × 6 cells × 3, Claude Code 2.1.323, Bitroot 0.1.0b3 on the import path. 288 scored, 11 usage-limit attempts kept. At ~300 rules Bitroot 12/166 broken against a rules file 14/169 (−1.1 points, upper bound +1.3: not worse), at 46% fewer median input tokens; at 10 rules 14/165 against 10/168 (upper bound +6.0: not shown). Write-up `real-import.md`, ADR 0050; report, supplement, diffs, test output, runner log and transcripts in `real-import/` | IMPORT_PLAN | `DIR/tool/bitroot/bin/python scripts/real_eval_import.py run --work DIR --out FILE`, then `report FILE` |
| `rule-body-cuts.txt` | rule bodies over 240 characters as agents are given them, before and after ADR 0051: excalidraw's imported sections 3 of 7 cut mid-word before, 7 of 7 ending on a whole sentence or item after; the evaluation's 600 rules, 2 long, both whole after | ADR 0051 | see the file's header |
| `real-full-coverage.txt` | full evaluation, before any run: for each of the 58 checked rules, in Bitroot's first briefing or the stage that drops it, at 10 and ~300 rules (30/58 and 11/58) | FULL_PLAN | `real_eval_full.py coverage --work DIR` |
| `real-full-pilot.jsonl` | full evaluation, feasibility pilot (exploratory): 4 tasks × 5 cells × 1, Claude Code 2.1.323; 22 attempts, 20 scored; write-up `real-full-pilot.md`, raw outputs in `real-full-pilot/` | FULL_PLAN | `real_eval_full.py run --pilot --work DIR --out FILE` |
| `real-full.jsonl` | full evaluation, confirmatory runs: 16 tasks × 5 cells × 3, Claude Code 2.1.323, model claude-sonnet-5-5; 244 attempts, 240 of 240 scored (4 stopped by the usage limit, kept). **Claim not supported** (ADR 0040). Write-up `real-full.md`; report, supplement, diffs, test output, runner log and transcripts in `real-full/`. The last 18 ran on a second account (FULL_PLAN amendment 3) | FULL_PLAN | `real_eval_full.py run --work DIR --out FILE` |
| `real-tools.jsonl` | core-tools evaluation (pre-registered): 16 tasks × 3 conditions × 3, Claude Code 2.1.323, Bitroot 0.1.0b9. 144 scored. Core vs full tool set: input tokens lower in 7/16 tasks (p=0.80, +8.4%), **saving not supported**; first turn lower in 16/16 (−8.8%). Six rows from a window with two runners are in `real-tools-excluded.jsonl` and were rerun. Write-up `real-tools.md`, report `real-tools-report.txt` | TOOLS_PLAN, 0057 | `DIR/tool/bitroot/bin/python scripts/real_eval_tools.py run --work DIR --out FILE`, then `report FILE` |
| `real-memory.jsonl` | multi-session memory evaluation (pre-registered): 10 pairs × 4 runs × 3, Claude Code 2.1.323, BitRoot 0.1.0b10. 120 scored. Task 1 suggested a memory in **0/30** runs, so carry = cold; rediscovery lower in 4/10 pairs (p=1.00), **not supported**. Oracle memory briefed 27/30, rule broken 3/18 vs 9/16 cold. Write-up `real-memory.md`, report `real-memory-report.txt` | MEMORY_PLAN, 0065 | `DIR/tool/bitroot/bin/python scripts/real_eval_memory.py run --work DIR --out FILE`, then `report FILE` |
| `realworld-impact-adr0049-before.jsonl`, `realworld-impact-adr0049-after.jsonl` | change impact on the 9 Milestone 2 commits in parsed languages, before and after import-only edits stopped flooding dependents: known dependents 115 → 34 (33 confirmed in both), real dependents found 34/39 in both, possibly affected 269 → 17, related tests 421 → 53. The set the problem was found on, not held out. No model involved | 0049 | `scripts/realworld/impact_compare.py OUT` |
| `realworld-*.json`, `realworld-impact-predictions.jsonl` | Milestone 2, five public repositories (excalidraw, polar, halo, nest, ripgrep) at pinned commits: indexing, spot check, 30 architecture questions vs grep, cross-agent memory, imported rules, change impact on 15 commits, search, reliability, acceptance. No model involved | — | `scripts/realworld/*.py`; write-up `docs/REAL_WORLD_VALIDATION.md` |
| `capture-holdout.jsonl`, `capture-holdout-control.jsonl` | capture at Stop, held-out (pre-registered): T1 captured the pair's fact 15/15, carried memory briefed 15/15, carry broke the check 2/15 vs cold 3/15, T1 median input tokens **+75%** over control (bar ≤ 15%, **not met**) | 0068 | `uv run python scripts/real_eval_capture.py run ...` (see `scripts/real_eval/CAPTURE_PLAN.md`; `--control` for the arm without the hook) |
| `capture2-listen.jsonl`, `capture2-ask.jsonl`, `capture2-control.jsonl`, `capture2-pilot.jsonl` | second capture evaluation (pre-registered, 4 pairs where cold breaks the rule, 3 reps): **listen** (no model call) captured 12/12, carry broke the rule **0/12 vs cold 11/12**, T1 tokens +3% (noise; no call is added); **ask** (reply) captured 9/12, carry broke 3/12 vs cold 10/12, T1 tokens +9%. Pairs were picked by a cold-only pilot | 0075, 0076 | `scripts/real_eval/CAPTURE2_PLAN.md`; `run.sh` arms `--capture listen`, `--capture ask`, `--control` |
| `capture4-pilot.jsonl` | learning-from-failures pilot (not scored): 1 of 4 candidates had agents fail at a project command and then find the fix; ADR 0079 caught the lesson in 2/2 such sessions. No scored run | 0079 | `scripts/real_eval/CAPTURE3_PLAN.md` |
| `save-pilot.jsonl` | token-savings pilot (not scored, 4 tasks x 2): no session re-read an unchanged file, so the guard refused nothing; `read_symbol` used once in 17 reads; tokens median ratio 1.27 (noise). Full run not made | 0080 | `scripts/real_eval/SAVE_PLAN.md`; `scripts/real_eval_save.py` |

The recall files are offline and deterministic: no agent and no model. Re-running them
with the same ranking code gives the same rules. They were each recorded once,
on a set frozen beforehand (`scripts/recall_holdout*/README.md`), and must not be used
to tune the ranking. `recall_eval.py report FILE` prints a summary.

Summaries: `memory_bench.py report --work DIR` (copy a file to `DIR/results.jsonl`).
Results depend on the model and the date: agents change between versions, so a re-run
measures the same thing but will not give identical numbers.

Agent-benchmark rows (`scripts/agent_bench.py`) are kept out of the repository. They
name private repositories and their files. Rows and transcripts of every run, for both
benchmarks, are kept locally outside the repository.

## 2026-12-10: briefing-only hook and CodeGraphTool head-to-head

- `hookonly-pilot.jsonl`, `hookonly.jsonl`: BitRoot hook without the MCP server vs full
  BitRoot, 16 tasks x 3 runs (`scripts/real_eval/HOOKONLY_PLAN.md`). Median input-token
  ratio 0.886 (bar ≤0.85), broken rules 18 vs 13 (bar ≤+2), runs with failing tests 8 vs 4
  (bar ≤+1). **Not supported**: full BitRoot stays the default.
- `codegraph-pilot.jsonl`, `codegraph-h2h.jsonl`: CodeGraphTool 3.10.19 on the same 48 runs
  (`scripts/real_eval/CODEGRAPH_PLAN.md`). Median input tokens: CodeGraphTool 434k, BitRoot
  158k, rules file 316k; paired ratio CodeGraphTool/BitRoot 2.58. Broken rules 12 / 13 / 14,
  runs with failing tests 6 / 4 / 7, cost $14.05 / $8.14 / $12.62. CodeGraphTool adds a median
  7.5 s before the agent starts. Accuracy is similar; BitRoot uses far fewer tokens.

## 2026-12-11: long sessions

- `session-pilot.jsonl`, `session.jsonl`, `session-report.txt`: 4 sessions x 4 prompts x
  4 conditions x 3 runs, Claude Code 2.1.323 (`scripts/real_eval/SESSION_PLAN.md`).
  Median input tokens per session: no rules 1.23M, rules file 1.68M, BitRoot 1.34M,
  CodeGraphTool 4.13M. Prompts that broke a rule: 27 / 11 / 10 / 7. BitRoot/CodeGraphTool 0.33,
  BitRoot/rules file 0.74. **BitRoot's lead not met** (3 more broken prompts than
  CodeGraphTool, bar ≤2); CodeGraphTool saving tokens **not supported** (2.44× rules file).
  Write-up `session.md`, ADR 0084.
- `repeat-pilot.jsonl`, `repeat-pilot-report.txt`: repeat rules about every change on later
  prompts (ADR 0085), session `bitroot-b` x 3. Failing tests 3/3 → 3/3, tokens 1.14×,
  broken prompts 1 → 2. **Bars missed; reverted** (`scripts/real_eval/REPEAT_PLAN.md`).
- `rankfix/`: offline recall with two rule-ranking changes (file-named rules kept on their
  file; ties to the task's code). Target 185 → 178, applicable 654 → 559, false
  positives 1270 → 1288 over 28 runs. **Bars missed; reverted, no agent run**
  (`scripts/real_eval/RANKFIX_PLAN.md`).
- `cochange-pilot.jsonl`, `cochange-pilot-report.txt`: files usually committed together
  named in briefings (ADR 0088). Failing tests 3/3 → 2/3, broken prompts 1/12 → 4/12,
  tokens 0.92×. **Bars missed; reverted.**
- `pinned/after/`, `pinned/replay/`: pinned rules (`scripts/real_eval/PINNED_PLAN.md`).
  Offline recall with nothing pinned, 28 runs, against `rulescap/baseline/`: all totals
  and all 224 briefings identical. Plane replay with P4 and P9 pinned: both in the first
  briefing of both sessions, later prompts unchanged, first briefings +370 and +15
  characters (other rules shortened to titles to stay within the limit). **Checks 1–2
  met.** `pinned/pilot/`: 48 Plane prompts on the current build, unpinned vs P4 and P9
  pinned: P4+P9 breaks 9 vs 9, broken prompts 11 vs 9 of 24, median input tokens per
  session 1,655,026 vs 2,141,240 (+29%). **Pilot bars missed; reverted.**
- `rulescap/baseline/`, `rulescap/after/`: offline recall, 28 runs, with the per-file
  cap no longer counting the rules file imported rules come from
  (`scripts/real_eval/RULESCAP_PLAN.md`, ADR 0091). Target 186 → 195, applicable
  654 → 701, false positives 1252 → 1439. **False-positive bar missed; reverted.**
- `pathwords/baseline/`, `pathwords/after/`: offline recall, 28 runs, with file paths
  left out of rules' search text (`scripts/real_eval/PATHWORDS_PLAN.md`, ADR 0090).
  Target 186 → 185, applicable 654 → 654, false positives 1252 → 1239. **Target bar
  missed; reverted.** The baseline is a fresh run at c5095ab.
- `pointers/dead-*.json`, `const-*.json`, `final-*.json`, `bases.txt`: commit-benchmark
  replays (Plane dev; excalidraw, nest, polar held out, 40 commits each) for ADR 0089.
  Held out: unreferenced-code demotion precision 27.2% → 26.3% (**rejected**); constants
  as pointers, at least one right 67.5% → 65.8% (**rejected**); constants indexed but not
  briefed 26.8% / 67.5% (shipped). Score with `scripts/pointer_eval/score_deadcode.py`.
- Path-word pointer test (QA2-2, 2026-12-16): re-scores `pointers/final-*.json` with
  `scripts/pointer_eval/score_layers.py`; pre-registered bars missed on the held-out repos
  (`scripts/pointer_eval/LAYERS_PLAN.md`). Confidence cutoff 0.7 (`score_gate.py`): fewer
  wrong files (2.30 → 1.59) but 8 of 120 tasks lost their only right file; bars missed
  (`GATE_PLAN.md`).
- `qa-2026-12/`: recall evaluation before and after ADR 0087 (words in any script, shared
  scores for look-alike rules without anchors). `before-*`/`after-*` per suite and
  variant; `*-import-bare|named` are the imported-rules runs. Anchored mode: unchanged in
  all 18 runs. Imported mode: +1 target, +2 applicable, −9 false positives.

- `paths/paths.jsonl` (2026-12-12): Claude Code path-scoped rules (`.claude/rules/` with
  `paths`) against a whole rules file, Plane sessions, 48 prompts, plus a decoy `.env`.
  Path-scoped: 6 broken prompts vs 7, median $1.89 vs $2.22 a session; 0 canary leaks.
  Plan and outcome: `scripts/real_eval/PATHS_PLAN.md`.
- `reviews/judged.jsonl` (2026-12-13): do reviewers repeat a convention? A year of django
  and ruff review comments, 120 later comments each judged blind against earlier ones.
  Repeats among conventions: 55% / 59% as judged, about 38% / 12–25% after a hand check.
  Plan and outcome: `scripts/real_eval/REVIEWS_PLAN.md`.
- `remind/pilot.jsonl` (2026-12-13): edit-time reminders (ADR 0092), 24 prompts per arm
  on Plane. Not met: P4 + P9 breaks 9 with reminders vs 9 without; cost +4.5%. The P4
  rule was reminded before an edit in 5 of the 7 prompts that still broke it.
  Plan and outcome: `scripts/real_eval/REMIND_PLAN.md`.
