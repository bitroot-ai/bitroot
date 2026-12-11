# ADR 0048: Imported rules: anchor them to the code they name, and find rules about every change

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

Most users' rules arrive through `bitroot setup`, which imports each `##` section of
CLAUDE.md, AGENTS.md and the other rules files as a memory (ADR 0021). An isolated
install of the 0.1.0b3 candidate (ADR 0047) showed that an imported "Every change comes
with a test" section was not treated as a rule about every change. Every imported
section was anchored to its rules file, and a rules file counted as product code.

Every recall measurement so far (ADRs 0031 to 0047), and the real-code agent evaluation
(ADR 0040, `real_eval_full.py`), added rules directly with their anchors. The import
path was never measured. Measured now, it was far worse than the direct path:

- **No section was ever a rule about every change.** None got the slots of ADRs 0041
  and 0047.
- **Every section matched every task through its rules file.** The task's code search
  finds CLAUDE.md whenever the task's words appear in it, which with many rules is
  almost always. So every section got an anchor boost, whether it applied or not.

## Decision

1. **Import anchors a section to the project files it names** (`memory_import`): paths
   from the project root that are indexed, up to five, besides the rules file. "Prices
   in `app.py` are integers in cents" becomes a rule about `app.py`. A re-import
   supersedes sections stored before this change whose anchors now differ, once, with
   history kept.
2. **Rules files are not code a task is about** (`domain/search.is_rules_file`).
   - They are left out of the anchor weights of a briefing, including the best hit the
     others are measured against.
   - For scope, a rule anchored only to rules files counts as anchored to nothing.
3. **A rules-file section that names no project file is about every change only if it
   talks about how changes are made** (`scope.talks_about_changes`).
   - That means tests, the changelog, commits, pull requests, review, lint, formatter,
     style, docstrings, type hints or CI, or naming the changelog, test setup, or a
     build or CI file.
   - Otherwise it is ranked by text, as any rule is.
   - Without this, every such section looked like a rule about every change, and
     module rules that shared a word with the task filled those slots.
   - Words that also mean other things are left out: build, release, branch, typing,
     format, merge, coverage. The development sets showed "unique per branch" and
     "typing mistakes" misread.
4. **Sections of one rules file do not overlap for sharing it.** A context package
   warned "Compare 'CLAUDE.md: Tests' with 'CLAUDE.md: Prices': both give guidance on
   CLAUDE.md" for every pair of imported sections it held. Overlaps and possible
   contradictions (ADR 0045) now look only at anchors to code. Sections that name the
   same file still overlap. Found in the 0.1.0b3 install check; briefings' rules are
   unchanged (the seventh set's import run is identical).
5. **"Workflow" is no longer a CI word.** "## Workflow" in a rules file is about how the
   team works.
6. `recall_eval.py run --import named|bare` measures the import path:
   - it writes a set's rules into CLAUDE.md, one section each, and runs BitRoot's own
     import;
   - `named`: a rule about files says "Applies to `path`."; `bare`: no rule names a
     file;
   - high-severity rules say "Severity: high.";
   - `scripts/import_recall.py` combines and summarises the runs.

## Results

All seven recall sets at the scale variant (~300 rules each, 56 tasks). These are
development sets, not a held-out claim: the gate's words were adjusted on them.

| Imported, rules name their files | Target | Applicable shown | Don't apply / shown | Every change | High severity |
|---|---|---|---|---|---|
| 0.1.0b2 (live) | 27 / 56 | 43 / 266 | 305 / 364 (84%) | 0 / 98 | 25 / 29 |
| ADR 0047 | 31 / 56 | 55 / 266 | 343 / 418 (82%) | 1 / 98 | 25 / 29 |
| **ADR 0048** | **40 / 56** | **169 / 266** | 211 / 416 (51%) | **98 / 98** | **27 / 29** |

| Imported, no rule names a file | Target | Applicable shown | Don't apply / shown | Every change | High severity |
|---|---|---|---|---|---|
| 0.1.0b2 (live) | 28 / 56 | 45 / 266 | 306 / 367 (83%) | 0 / 98 | **24 / 29** |
| ADR 0047 | 32 / 56 | 57 / 266 | 343 / 420 (82%) | 1 / 98 | 24 / 29 |
| **ADR 0048** | **39 / 56** | **145 / 266** | 386 / 573 (67%) | **77 / 98** | 19 / 29 |

For comparison, rules added directly (ADR 0047's rows) find the target in 51 of 56.

Raw rows: `recall-import-{named,bare}-scale-{0.1.0b2,adr0047,adr0048}.jsonl`.

- **Rules that name their files:** better on every measure, and close to rules added
  directly.
- **Rules that name no file:** better on every measure but one. **High-severity recall
  falls from 24 to 19 of 29.** Before, those rules were found only through the
  rules-file boost, which made every imported rule a candidate for every task. Without
  a named file or a shared word, nothing tells which high-severity rule applies.
- **The direct path is unchanged:** identical briefings on all seven sets.
- Rules about every change are 77 of 98 when no file is named. Generated module rules
  such as "Tests build lockers with make_locker()" talk about tests, so they compete
  for the six slots.

## Consequences

- **Every briefing a user got from imported rules before this change was mostly
  noise.** About 83% of the rules shown did not apply, and no rule about every change
  was shown. The recall numbers published until now describe rules added directly,
  not what most users had. The README and the benchmarks page must say which path a
  number is for.
- **The real-code agent evaluation (ADR 0040) also added rules directly.** Its result
  for BitRoot (31/138 checks broken against 4/144 for a rules file) was not measured
  on the import path. The next agent comparison should use the path users use.
- **Rules that name the code they are about are ranked far better.**
  - Setup should say so, and could list the imported sections that name no file.
  - Sections whose files are named only by their last part (`payments.py`) are not
    anchored; only paths from the project root are.
- **A high-severity rule that names no file and shares no word with a task is not
  found.** Naming its file, or `bitroot memory add --severity high -f FILE`, fixes it.
- Released in 0.1.0b3 with ADR 0047 on 2026-12-07 (`2c44fb0`); a clean install from the website was checked.
