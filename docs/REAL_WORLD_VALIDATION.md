# Milestone 2: Real-World Repository Validation

Run on 2026-12-05 against BitRoot at `6b7a3a8` (branch `m2-realworld`), with no
configuration beyond `bitroot init` and `bitroot index`. Every number below comes from
a script in `scripts/realworld/` and a file in `docs/benchmarks/realworld-*`. Where
something is a judgement or a hypothesis, it says so.

## Executive summary

**BitRoot handles unfamiliar Python and TypeScript repositories without
configuration, but not Java or Rust.**

- **Indexing is complete and consistent everywhere.** Every file git tracks was
  either indexed or skipped by a stated rule (binary, generated, too large, symlink),
  in all five repositories. An incremental index equals a clean one, and a killed index
  recovers. Polar (7,180 tracked files, the largest repository measured so far) took
  28.7 s, 381 MB peak memory and 238 MB of disk.
- **Only Python, TS/JS (and Go) are parsed.** Halo's 1,443 Java files and ripgrep's
  105 Rust files produce no symbols, relationships or impact analysis. BitRoot also
  does not index the words inside them, so the file search falls back to paths.
  On the 12 architecture questions for these two repositories, BitRoot put an expected
  file in the top 3 once. A keyword grep did so nine times.
- **On parsed code, context retrieval beats grep.** On polar, excalidraw and nest, an
  expected file was in BitRoot's top 3 for 13 of 18 questions, against 7 of 18 for
  grep. On each repository's own commit history (`bitroot acceptance`), BitRoot put a
  changed file in the top 5 for 76–78% of commits; the grep baseline managed 49–78%.
- **Cross-agent memory works through both agents' real entry points.** This was driven
  without a model. In all five repositories, a finding recorded through Claude Code's
  path reached Codex's path in a fresh session after a person approved it, and the
  reverse also held (5/5 each way). Unapproved suggestions stayed invisible (5/5). The
  findings survived a full re-index (5/5). None appeared for unrelated tasks (0/10).
  However, **two contradictory approved rules are both briefed as "Team rules… Follow
  them"**, with no conflict marker.
- **Change impact is accurate when the code is resolvable.** Across 9 real commits in
  parsed languages, BitRoot found 34 of 39 real dependents outside the changed files.
  It listed the commit's own test for 6 of the 8 commits that had tests. Two defects
  hurt it:
  - **Edited import lines flood the report.** Changing import lines counts as
    "module-level code changed", so every importer becomes a known dependent. On one
    polar commit that gave 87 known dependents, of which 7 are real, and 379 related
    tests.
  - **Calls through injected properties are not followed.** Nest's DI-style
    `this.guardsConsumer.tryActivate(...)` was missed, losing 4 real dependents.
- **Exact-name search fails for central names that share a stem with many others.**
  Nest's `Injectable` decorator ranks 70th for the query `Injectable`. The same class
  of miss fails the acceptance check "brief finds the code and memory" on nest, halo
  and polar.
- **No critical blocker was found, so no code was changed.** Nothing crashed, lost
  data or corrupted an index. The large gaps are missing language support and ranking
  behaviour, which belong to the fix phase.

**Ready for developer-experience work?** For Python/TS teams, mostly yes. For the
general claim ("unfamiliar codebases"), not yet. Fix two things first, so the first
contact with a Java or Rust repository is not worse than grep:

- index the words inside every source file;
- make exact names win in search.

Both are small (see Recommendations).

## Repository matrix

Shallow clones (`--depth 60`; halo deepened to 460 to reach Java commits) under
`~/.cache/bitroot-realworld/repos`, with git hooks disabled. No repository code,
install script or build was run.

| Category | Repository | Commit | Licence | Tracked files | Size (no .git) | Languages | Frameworks | Architecture |
|---|---|---|---|---|---|---|---|---|
| React + TS frontend | [excalidraw/excalidraw](https://github.com/excalidraw/excalidraw) | `4372494df0805507ec302026cdc69ae76b9304dc` | MIT | 1,438 | 60 MB | TS, TSX, SCSS | React 19, Vite, Jotai, Vitest, pnpm | App on a component library; scene model, renderer split into static/interactive canvases; action registry |
| Python + FastAPI backend | [polarsource/polar](https://github.com/polarsource/polar) | `91cf4229b69c113b366024d59e9bf572a16be2bd` | Apache-2.0 | 7,180 | 146 MB | Python, TS/TSX, HCL | FastAPI, async SQLAlchemy, Alembic, Dramatiq, Next.js | ~100 domain modules (endpoints/service/repository/schemas); generated SDKs in `sdk/` |
| Java + Spring Boot | [halo-dev/halo](https://github.com/halo-dev/halo) | `6664a2cf953770b54c92b31cf064ce93adf87ea1` | GPL-3.0 | 3,575 | 27 MB | Java, TS, Vue | Spring Boot 3 WebFlux, Spring Security, R2DBC, PF4J, Vue 3 | Kubernetes-style extension API with reconcilers, plugin system, functional routes; Vue console |
| Node + TS monorepo | [nestjs/nest](https://github.com/nestjs/nest) | `83d65dc57a82d81e640626e235bec280e2c791aa` | MIT | 2,828 | 18 MB | TS | Node, Lerna/npm workspaces, Mocha, Express/Fastify, RxJS | DI container, module scanner, router, transport adapters as separate packages |
| Rust systems | [BurntSushi/ripgrep](https://github.com/BurntSushi/ripgrep) | `3e85c6c148fdce38a99ceeb9d2780dc7b03b4a4f` | Unlicense/MIT | 231 | 4 MB | Rust | Cargo workspace | CLI over crates: searcher, matcher trait, ignore (parallel walker), printer, globset |

Netflix/dispatch was the first FastAPI choice. It was dropped because the repository
is archived (last push 2025-09-03), and polar replaced it. Metadata is in
`scripts/realworld/repos.json`.

## Method

Every repository has its own `BITROOT_HOME`. BitRoot ran from this worktree's venv,
through its CLI, its MCP server over stdio (Python `mcp` client) and its prompt hook,
as an agent would. No language model was called. Claude Code's quota was being used by
the parent evaluation, and Codex's plan quota is exhausted until 2027-01-04.

| Step | Script | Output |
|---|---|---|
| Clone, index, completeness, parse coverage | `index_bench.py clone` / `index` | `realworld-index.json` |
| Symbol spot check against the source | `spot_check.py` | `realworld-spotcheck.json` |
| 30 architecture questions, BitRoot vs grep | `understanding.py` | `realworld-understanding.json` |
| Same with file words for Java/Rust (experiment only) | `BITROOT_BIN="… bitroot_more_words.py" RW_HOME_TAG=-words` | `realworld-understanding-words.json`, `realworld-index-words.json` |
| Cross-agent memory | `cross_agent_memory.py` | `realworld-cross-agent.json` |
| Repositories' own AGENTS.md/CLAUDE.md/ADRs | `imported_rules.py` | `realworld-imported-rules.json` |
| Change impact, 15 real commits | `impact.py`, then hand review | `realworld-impact-predictions.jsonl`, `realworld-impact.json`, `scripts/realworld/impact_review.json` |
| Search accuracy and latency | `search_perf.py search` | `realworld-search.json` |
| Incremental, consistency, interrupted index | `search_perf.py reliability` | `realworld-reliability.json` |
| Blueprint acceptance test | `bitroot acceptance REPO --home … --json` | `realworld-acceptance.json` |

**Ground truth.** For understanding questions, I chose the expected files by reading
the source before scoring. They are in `questions.json`.

For change impact, BitRoot's prediction is written before any ground truth is
computed. Ground truth is computed in two passes:

1. **Name screen.** A screen finds files that mention a changed name (via `git grep`),
   one and two hops out.
2. **Hand review.** I read every commit's code, because the name screen over-counts
   same-name collisions and misses arrow functions in hunk headers. The reviewed
   verdicts are in `scripts/realworld/impact_review.json`, and the figures below come
   from that file. Predicted files I could not confirm are counted as "unconfirmed",
   not as wrong.

## Per-repository results

### polar (Python FastAPI + Next.js, 7,180 files)

- **Index.** Index ran in 28.7 s, with 381 MB peak RSS and a 238 MB database. It
  stored 51,371 symbols and 127,186 relationships (92,181 resolved), plus 721 HTTP
  routes. 69 TS files parsed partially: JSX text with `&`, and `typeof import()`
  generic arguments. Python parsing was exact in the spot check: 30/30 top-level names
  in 4 files.
- **Understanding.** An expected file was in the top 3 for 4 of 6 questions (grep: 1).
  Misses:
  - **Auth:** generated SDK copies (`sdk/python/…/v2026_04`, `v2026_10`, `v2027_01`,
    `server/packages/sdk/…`) fill the top 5. Polar marks `sdk/python/**` as
    `linguist-generated` in `.gitattributes`, but BitRoot does not read that.
  - **Data access:** "sessions and repositories" matched service files that use
    sessions, not `kit/repository/base.py`.
- **Imported rules.** BitRoot imported 32 memories (AGENTS.md, CLAUDE.md, 16 ADRs).
  For 6 tasks each written to need one ADR, that ADR was in the briefing 6/6 times.
  These tasks were not held out. Gaps:
  - the ADR template became a memory ("ADR-NNNN: Short decision title");
  - 8 nested AGENTS.md/CLAUDE.md files (`server/`, `clients/`, …) were not imported.
- **Acceptance.** Retrieval on 39 commit subjects put a changed file in the top 5 for
  77% (grep 49%) and in the top 10 for 90% (64%). It failed "brief finds the code and
  memory" for `createClient`.

### excalidraw (React + TS, 1,438 files)

- **Index.** Index ran in 4.4 s, with 6,179 symbols and 22,000 relationships. 296
  tracked files were skipped as binary (fonts, images), too large or generated, all
  accounted for. 5 test files parsed partially (`typeof import()` in a generic
  argument).
- **Spot check.** Exported constants built by a call are not symbols, e.g.
  `export const actionDeleteSelected = register({...})`. Every action in the action
  registry is one of these. A local `const nextElements = elements.map(el => …)` is
  stored as a *function*.
- **Understanding.** 4/6 in the top 3 (grep 4/6). Misses:
  - the hosted-app entry point (`excalidraw-app/index.tsx`): `components/App.tsx` won;
  - payload encryption (`data/encryption.ts`).
- **Imported rules.** 13 memories from AGENTS.md, CLAUDE.md and
  `.github/copilot-instructions.md`; 2 of 3 matching tasks were briefed with their
  rule.
- **Acceptance.** Passed all checks. Retrieval: top 5 76% (grep 63%), top 10 82%
  (74%).

### nest (TS framework monorepo, 2,828 files)

- **Index.** Index ran in 7.3 s, with 12,017 symbols and 23,978 relationships; 47
  routes were found, from the samples. 43 barrel files parsed partially:
  `export type * from` is not in tree-sitter-typescript 0.23.2. Their imports were
  still recovered (checked with `bitroot outline`).
- **Understanding.** 5/6 in the top 3 (grep 2/6). This was the strongest result: DI,
  scanner, router and guards questions all landed on the right files.
- **Search.** The exact-name defect is worst here:
  - `Injectable` (the decorator) ranks 70th for the query `Injectable`, behind
    `inject*` names boosted by recent git activity;
  - exported constants (`PIPES_METADATA`, `ROUTES`, …) are found in the top 10 for
    only 4 of 15.
- **Acceptance.** Retrieval top 5 78% (grep 78%). It failed "brief finds the code and
  memory" for `Injectable`, for the reason above.

### halo (Spring Boot + Vue, 3,575 files)

- **Index.** Index ran in 4.1 s. Only the TS UI is parsed: 3,743 symbols, all from
  `ui/`. 1,443 Java and 430 Vue files have no symbols, no relationships and no file
  words, and no HTTP routes were found (Spring routes are invisible).
- **Understanding.** 0/6 in the top 3 (grep 4/6). Every backend question returned UI
  TypeScript or Markdown.
  - With file words indexed for Java and Vue (experiment): still 0/6 in the top 3, but
    6/6 in the top 10.
- **Change impact.** BitRoot reported "no parser for java" for all 3 Java commits:
  no symbols, dependents or tests.
- **Imported rules.** Only the root AGENTS.md/CLAUDE.md (5 memories) were imported; 10
  nested instruction files (`api/`, `application/`, `ui/`, `platform/…`) were not.
- **Acceptance.** Retrieval top 5 45% (grep 60%). It failed "brief finds the code"
  for `Configuration`.

### ripgrep (Rust, 231 files)

- **Index.** Index ran in 0.7 s, with **0 symbols**: Rust is detected but not parsed.
- **Understanding.**
  - Default: 1/6 in the top 3 (grep 5/6). Briefings contained only Markdown (README,
    GUIDE, FAQ, CHANGELOG).
  - With file words for Rust (experiment): 4/6 in the top 3, so most of the gap is
    the missing file words, not the missing parser.
- **Change impact.** Nothing was analysed for any of the 3 commits.
- **Acceptance.** It failed at step 4: "no function or class to anchor knowledge
  to".

## Claude vs Codex

Measured without models:

- **Same hook, same answer.** The same prompt sent as a Claude `UserPromptSubmit`
  event and as a Codex one (with its extra `turn_id`/`model` fields) gave
  byte-identical briefings: 15/15 prompts across 5 repositories.
- **Both MCP entry points work on every repository.**
  - Claude's entry, `bitroot mcp -p ROOT`, and Codex's, `bitroot mcp` started in a
    subfolder with no `-p`, served the same 11 read tools. With `--allow-writes`,
    both also offer the write tools.
  - Provenance records the client name each one sent (`claude-code`,
    `codex-mcp-client`).
- **Live comparison: pending.**
  - No live Claude Code runs were made, to leave the plan's 5-hour quota to the
    running 240-run evaluation.
  - Live Codex runs wait for its quota, which returns on 2027-01-04.
  - Earlier live evidence remains the single Codex CLI 0.174.0 check in ADR 0033 and
    the 4 Codex runs of the pilot (ADR 0037).
  - Not measured here: whether either agent would call the MCP tools unprompted, rule
    adherence, cost.
- **One practical difference.** Codex runs a new hook only after the user trusts it
  in `/hooks`. Until then Codex gets MCP only and no briefing; Claude Code has no
  such step. This was not exercised here (hook trust is never bypassed).

## Cross-agent memory

`cross_agent_memory.py` checked these per repository. Each step is a new process and a
new session id.

| Check | polar | excalidraw | nest | halo | ripgrep |
|---|---|---|---|---|---|
| Claude records → outcome | suggested | suggested | suggested | suggested | suggested |
| Codex sees it before approval (MCP, context, hook) | no | no | no | no | no |
| Codex sees it after `memory approve` (rank in `retrieve_memory`, context, hook) | 1, yes, yes | 1, yes, yes | 1, yes, yes | 1, yes, yes | 1, yes, yes |
| Author / confidence seen by Codex | claude-code / asserted | same | same | same | same |
| Codex records → Claude sees after approval | 1, yes, yes | 1, yes, yes | 1, yes, yes | 1, yes, yes | 1, yes, yes |
| Either finding in the briefing for an unrelated task | no | no | no | no | no |
| Contradicting rule on the same anchor flagged by `memory overlaps` | yes (conventions) | yes (conventions) | no (notes) | no (notes) | no (notes) |
| Briefing shows both contradicting rules | yes | yes | yes | yes | yes |
| Both still present and retrievable after `index --full` | yes | yes | yes | yes | yes |

- **Accuracy and provenance.** Correct everywhere: the agent's name, `asserted` until
  verified, and approval by a named person.
- **Relevance.** No false positives on unrelated prompts. With only 2–3 memories,
  though, a relevant prompt also brought the other agent's unrelated finding
  (polar: the AuthSubjectMiddleware note in a repository-method task).
- **Conflicts are the weak spot.**
  - `memory overlaps` flags same-anchor pairs only for normative kinds (convention,
    constraint, decision), so two contradictory `note`s go unnoticed.
  - Even a flagged pair is briefed as two equally binding "Team rules that apply.
    Follow them" lines, with nothing saying they disagree.

## Indexing and search performance

| Repo | Tracked | Stored | Parsed files | Symbols | Relationships (resolved) | Routes | First index (s) | Peak RSS (MB) | DB (MB) | Source (MB) | No-op re-index (s) | `--full` (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| excalidraw | 1,438 | 1,142 | 812 (5 partial) | 6,179 | 22,000 (12,439) | 0 | 4.4 | 123 | 33 | 60 | 0.83 | 0.87 |
| polar | 7,180 | 6,925 | 5,891 (69 partial) | 51,371 | 127,186 (92,181) | 721 | 28.7 | 381 | 238 | 146 | 1.23 | 1.99 |
| halo | 3,575 | 3,555 | 1,031 (6 partial) | 3,743 | 9,698 (6,374) | 0 | 4.1 | 104 | 26 | 27 | 0.94 | 0.99 |
| nest | 2,828 | 2,823 | 2,388 (43 partial) | 12,017 | 23,978 (17,044) | 47 | 7.3 | 135 | 49 | 18 | 0.57 | 0.66 |
| ripgrep | 231 | 221 | 0 | 0 | 0 | 0 | 0.7 | 68 | 0.7 | 4 | 0.59 | 0.63 |

- **Completeness.** Every repository satisfies: stored + skipped by rule = git's
  tracked files. No stored file was missing on disk, and there were no duplicate
  symbols. `doctor` is `ok` everywhere.
- **Speed.** The `--full` re-index is fast because unchanged content is not re-parsed
  (parsed hashes are kept).
- **Search accuracy** (`search_perf.py`):

  | Lookup | Result |
  |---|---|
  | Indexed, unique symbol names (25 per parsed repository) | hit@1 91/100, hit@10 100/100 |
  | Exported non-function constants | hit@10 38/60 (nest 4/15) |
  | Java type names (path only) | hit@10 12/15 |
  | Rust items (path or Markdown only) | hit@10 9/15 |
  | Central names shared by many identifiers | can rank far down (`Injectable` #70) |

- **Latency.**

  | Query | excalidraw | polar | halo | nest | ripgrep |
  |---|---|---|---|---|---|
  | MCP `search_code`, median (p90) ms | 22 (32) | 42 (67) | 21 (28) | 22 (31) | 2 |
  | MCP `retrieve_context`, ms | 310 | 1,533 | 113 | 340 | 5 |
  | Prompt hook, process included, median s | 0.74 | 1.67 | 0.74 | 0.70 | 0.51 |
  | CLI `search`, process included, median s | 0.48 | 0.53 | 0.52 | 0.64 | — |

  Polar's briefing is far above the 63 ms measured on Plane. It is within the hook's
  30 s timeout but noticeable per prompt.
- **Incremental indexing** (throwaway worktrees of nest and polar):

  | Change | nest (s) | polar (s) |
  |---|---|---|
  | One edited file | 1.6 | 3.7 |
  | Twenty edited files | 1.5 | 3.6 |
  | Delete one file and rename another | 1.4 | 3.4 |

  The edited symbol was found right away. Deleted and renamed paths left no symbols
  and no relationships pointing at missing files. The incremental index had exactly
  the same file, symbol, relationship and import counts as a clean index of the same
  tree.
- **Interrupted index.**
  - **Killed during a first index** (nest after 1.5 s, polar after 6 s): status
    `never_indexed`, last run `failed`, doctor `warning`. The next `index` succeeded
    and matched a clean index exactly.
  - **Killed during `--full` on an indexed project** (polar, after 1 s): the previous
    index stayed intact (51,371 symbols), doctor `ok`, briefings still served, and the
    next index found 0 changes.

## Change-impact accuracy

15 real commits, 3 per repository; hand review in `scripts/realworld/impact_review.json`.

| Repo | Commit | Change | Real outside dependents | BitRoot known (confirmed) | Potential | Found | Commit's test predicted |
|---|---|---|---|---|---|---|---|
| polar | 0c26f7c | private `_request` retry | 0 (4 same-file callers) | 0 (+4 same-file, all right) | 1 | — | yes |
| polar | 35f5e7e | redaction, `configure_logfire`, `before_send` | 7 | 87 (7) | 255 | 7/7 | yes (3/3), among 379 |
| polar | dc39c7f | rename TS types | 0 | 2 (0) | 3 | — | yes |
| nest | 1d4240e | `GuardsConsumer.pickResult` | 4 (two hops, via injected property) | 0 (+1 same-file) | 0 | 0/4 | yes |
| nest | 61580e2 | `resolvePerContext.pluckInstance` | 2 | 0 | 1 (1) | 1/2 | no |
| nest | 3b04bb2 | `HttpException.createBody` | 21 | 21 (21) | 0 | 21/21 | yes |
| excalidraw | f4e5226 | private woff2 helper | 0 (1 same-file) | 0 (+1 same-file) | 0 | — | (none in commit) |
| excalidraw | 542ad76 | `handleSelectionDragOnPointerUp` | 1 | 1 (1) | 1 | 1/1 | no |
| excalidraw | 2c3dcc0 | `selectGroupsFromGivenElements` | 4 | 4 (4) | 8 | 4/4 | yes |
| halo | 4e3e9da, e5a852db, f120863e | Java | 0, 0, 0 | not analysed | — | — | no |
| ripgrep | b674410, 9c49a25, 8bc7a7a | Rust | 0, 2, 0 | not analysed | — | 0/2 | no |

Totals for the 9 commits in parsed languages:

- **Recall.** 34 of 39 real dependents were found.
- **Known-dependent precision.** 33 of 115 listed files are confirmed. The low figure
  is driven by one commit, polar `35f5e7e`: without it, 26/28.
- **Tests.** The commit's own test was listed for 6 of the 8 commits that had one.
- **Potentially affected files.** These are speculative and are not counted. There
  are 269 of them, 255 from polar `35f5e7e`, and most were not checked one by one.

For Java and Rust, BitRoot says plainly that it has no parser and reports nothing else.

**Later (ADR 0049, 2026-12-08):** bug 4 below is fixed. On the same 9 commits, 33 of 34
known dependents are confirmed and 34 of 39 real dependents are still found; polar
`35f5e7e` lists 7 known dependents instead of 87. The numbers above are kept as
measured at the time.

## Bugs and limitations

Each is reproducible from the files named. None was fixed here.

| # | Severity | Finding | Evidence |
|---|---|---|---|
| 1 | High | Java, Rust (and Vue, Kotlin, C#, …) are not parsed: no symbols, relationships, routes, impact, symbol anchors | `realworld-index.json` (`not_parsed_by_language`), impact on halo/ripgrep, acceptance on ripgrep |
| 2 | High | Words inside unparsed source files are not indexed (`WORD_LANGUAGES` in `services/indexing.py`, which also omits Go), so search on Java/Rust repositories sees paths and Markdown only | understanding halo 0/6, ripgrep 1/6 in top 3; experiment with words: ripgrep 4/6, halo 6/6 in top 10 |
| 3 | High | Exact symbol names lose to stem/prefix matches boosted by recent git activity: `Injectable` ranks 70th; the acceptance check "brief finds the anchored code" fails on nest, halo and polar | `bitroot search Injectable -k symbol`, `realworld-acceptance.json` |
| 4 | High | Edited import lines count as module-level code changed, so every importer becomes a known dependent and their tests related (polar `35f5e7e`: 87 known, 7 real; 379 tests) | `impact_review.json`; `files[].module_lines` = import lines |
| 5 | Medium | Calls through an injected or instance property (`this.guardsConsumer.tryActivate`) are not resolved, so DI-heavy code loses real dependents | nest `1d4240e`, `61580e2` |
| 6 | Medium | Contradictory approved rules are briefed side by side as binding, without a conflict marker; `overlaps` ignores non-normative kinds | `realworld-cross-agent.json` (`conflict`) |
| 7 | Medium | Generated code marked in `.gitattributes` (`linguist-generated`) is indexed and ranked like source; polar's SDK copies crowd briefings | polar auth question |
| 8 | Medium | Exported constants whose value is not a function are not symbols (`actionDeleteSelected`, `NestFactory`, `PIPES_METADATA`) | `realworld-spotcheck.json`, `realworld-search.json` (`exported_constants`) |
| 9 | Medium | Nested AGENTS.md/CLAUDE.md are not imported (polar 8, halo 10); an ADR template is imported as a memory | `realworld-imported-rules.json` |
| 10 | Low | tree-sitter-typescript 0.23.2 rejects `export type *`, `typeof import()` as a type argument and some JSX text; files parse partially (123 across the repositories), imports still recovered | `parse_errors_sample` in `realworld-index.json` |
| 11 | Low | A local variable holding a call with an arrow-function argument is stored as a function, sometimes as top-level (`nextElements` in `actionDeleteSelected.tsx`) | spot check |
| 12 | Low | Scale: polar's briefing takes 1.5–1.7 s, its index 29 s at 381 MB, its database 238 MB | `realworld-search.json`, `realworld-index.json` |
| 13 | Low | Spring and Vue HTTP routes are invisible (0 routes for halo) | `realworld-index.json` |

**Hypotheses, not measured.**

- Ranking: #3 probably comes from stemming (`injectable` → `inject`) combined with the
  recency multiplier, judging by `--explain` output.
- Generated code: excluding `linguist-generated` paths would likely fix the polar auth
  miss. This was not tried.

## Recommendations (prioritised)

1. **Index file words for every source language** (#2). The change adds languages to
   `WORD_LANGUAGES` (plus a scanner version bump so existing indexes refresh). It
   lifted ripgrep from 1/6 to 4/6 top-3 answers in the experiment, at +0.2 s and
   +0.9 MB. Add Go at the same time.
2. **Exact identifier matches rank first** (#3). An exact (case-insensitive) symbol
   name should outrank stem and recency matches. Re-run the acceptance test and the
   held-out recall sets afterwards, since ranking feeds briefings.
3. **Do not treat import-only edits as module-level changes** (#4). Compare imports
   as imports; propagate only to importers of names that changed.
4. **Mark conflicts in briefings and widen overlap detection** (#6). Overlap detection
   should cover all kinds on the same anchor, and the briefing should say "these rules
   disagree; ask" rather than "follow them".
5. **Read `.gitattributes`** (`linguist-generated`, `linguist-vendored`) and down-rank
   or skip those paths (#7).
6. **Parsers for Java and Rust**, then Vue SFC script blocks (#1, #13), with Spring
   and Axum/Actix route detection. This is the largest item and the real generality
   gap.
7. Smaller fixes:
   - extract exported constants (#8);
   - import nested instruction files and skip ADR templates (#9);
   - upgrade tree-sitter-typescript (#10);
   - follow typed constructor-injected properties (#5).
8. **Measure what this run could not.** Run live Claude Code and Codex on these
   repositories once quotas allow: Codex after 2027-01-04, Claude after the full
   evaluation ends. Also measure briefing latency at polar's scale after items 1–2.

**Developer-experience work.** Start it now for Python/TS users, if it is wanted. Do
items 1–3 first: they are small, and without them the first experience on a Java or
Rust repository, or with a central framework name, is worse than grep. BitRoot's
foundations are not the risk:

- indexing completeness;
- incremental consistency;
- crash recovery;
- the cross-agent memory pipeline.

All held on every repository.
