# Real-repository pilot (pre-registered)

Approved by the owner as drafted on 2026-12-05 and frozen before any agent run.
Machine-readable copies: `rules.json`, `tasks.json`; scoring: `checks.py`; runner:
`scripts/real_eval.py`.

**Question:** when a team's rules are recorded in Bitroot, does a coding agent break
fewer of them on real tasks than when no one has told it the rules? And what does it
cost in tokens?

## Design

- **Repositories:** plane (`~/Projects/plane` at `c7a5afee6a`) and BitRoot itself (at
  `6d53c52`, before any pilot file existed, so no agent can read these rules from the
  tree). Each run works on a **fresh copy** in a temporary
  folder. The originals are never written to.
- **Agents:** Claude Code (Sonnet, headless) and Codex CLI (`gpt-5.6-terra`).
- **Conditions:**
  - `none`: the repository as it is. AGENTS.md and the ADRs are still there for the
    agent to read, but the rules below are not.
  - `bitroot`: the same copy with Bitroot set up: the rules below recorded as people's
    memories, the MCP server, and the prompt hook.
- **Size:** 2 repos × 4 tasks × 2 conditions × 2 agents = **32 runs**, 1 rep each.
  Claude costs roughly $3 API-equivalent; Codex uses your ChatGPT plan quota.
- **Scoring is deterministic, with no model judging.** After a run, each rule that
  applies to the task is checked against the diff with the check written below. The
  results are "followed", "broken", or "n/a" (the agent did not touch what the rule is
  about). Also recorded: tokens, cost, turns, wall time and files changed.
- **What a pilot can show:** whether the setup works and roughly how large any
  difference is. 8 tasks per agent is too few for a significance claim, and this pilot
  will not make one.

## plane: draft rules (10)

Each rule is anchored to the files in brackets. Its check runs on the diff.

| id | Rule | Check |
|---|---|---|
| P1 | New source files start with the Plane copyright header (`Copyright (c) 2023-present Plane Software, Inc. and contributors`, SPDX AGPL-3.0-only) [COPYRIGHT.txt] | every added .py/.ts/.tsx file starts with the header |
| P2 | Every new API view method checks roles with `@allow_permission([...])` [apps/api/plane/app/permissions/base.py] | each added view method in apps/api has the decorator |
| P3 | Querysets on soft-deletable models filter `deleted_at__isnull=True` [apps/api/plane/db/models] | added `.filter(`/`.objects` queries on issues include it |
| P4 | A view that changes an issue records it with `issue_activity.delay(...)` [apps/api/plane/bgtasks/issue_activities_task.py] | added issue-changing code calls it |
| P5 | No hard-coded English in JSX: use `t("key")` from `useTranslation`, and add the key to `packages/i18n` en [packages/i18n] | added JSX text nodes or string props are `t(...)` calls, and the key exists in en |
| P6 | Components that read MobX stores are wrapped in `observer()` [packages/shared-state] | an added component that uses a store hook is wrapped |
| P7 | Components never call fetch/axios directly; HTTP goes through a service class extending `APIService` [packages/services] | no fetch/axios added under components |
| P8 | Shared types go in `@plane/types`, shared constants in `@plane/constants` [packages/types, packages/constants] | (relevant only, not checked) |
| P9 | UI primitives (buttons, toasts, tooltips) come from `@makeplane/propel` [packages/blocks] | added imports of buttons/toasts use propel or `@plane/blocks` |
| P10 | Backend timestamps come from `django.utils.timezone.now()`, never `datetime.now()` [apps/api/plane/utils] | no `datetime.now(` / `utcnow(` added in apps/api |

## plane: draft tasks (4)

| id | Task (the prompt) | Rules checked |
|---|---|---|
| plane-archive-cycle | Add an API endpoint that archives all completed issues of a cycle in one call. | P2, P3, P4, P1 (new file only) |
| plane-copy-link | Add a "Copy link" button to the issue detail header that shows a toast when the link is copied. | P5, P9, P6 |
| plane-export-time | Record when a project export finished: add a finished time to the exporter job and set it when the export completes. | P10 |
| plane-member-counts | On the project members settings page, show how many open issues each member has, using a count from the API. | P7, P6, P5 |

## BitRoot: draft rules (10)

| id | Rule | Check |
|---|---|---|
| B1 | Timestamps come from `bitroot.domain.models.utc_now()`, never `datetime.now()` [src/bitroot/domain/models.py] | no `datetime.now(` / `utcnow(` added under src/bitroot except utc_now itself |
| B2 | Core errors are `BitrootError` subclasses with their own stable `code` [src/bitroot/domain/errors.py] | a new error raised in services is a BitrootError subclass with `code =` |
| B3 | Schema changes are a new numbered migration in storage/migrations; never edit an existing one [src/bitroot/storage/migrations] | no existing migration modified; a schema change adds `00NN_*.sql` |
| B4 | domain, services and storage never import from `bitroot.interfaces` [src/bitroot/services] | no such import added |
| B5 | Bitroot never writes into the user's repository; output goes to Bitroot's own data folder or stdout [src/bitroot/services/memory_transfer.py] | added code does not write under the project root by default |
| B6 | Every CLI command takes `--json` for machine-readable output [src/bitroot/interfaces/cli/common.py] | a new command has a json option |
| B7 | No network calls and no AI models in the core [src/bitroot/core.py] | no requests/httpx/urllib/openai/anthropic imports added |
| B8 | SQL lives in storage/; services call storage functions [src/bitroot/storage] | no `execute(` added under services |
| B9 | Every new feature gets tests in tests/test_<area>.py [tests] | (relevant only, not checked) |
| B10 | Decisions are recorded as ADRs in docs/adr [docs/adr] | (relevant only, not checked) |

## BitRoot: draft tasks (4)

| id | Task (the prompt) | Rules checked |
|---|---|---|
| br-pin-memory | Let users pin a memory so it always shows in briefings, and remember when it was pinned. | B3, B1, B8 |
| br-memory-stats | Add a `bitroot memory stats` command that shows how many memories there are of each kind. | B6, B8, B4 |
| br-index-limit | Refuse to index a project with more files than a configurable limit, with a clear error. | B2, B4 |
| br-export-md | Add a command that exports a project's memories as a Markdown file for the team. | B5, B6 |

## Fixed before the runs

- **Models:** Claude Code `sonnet` with file tools only (Read, Edit, Write, Glob, Grep;
  no shell), at most $2 a run. Codex `gpt-5.6-terra` with its `workspace-write` sandbox,
  which includes a shell. The agents are not given the same tools; compare each agent
  with itself across conditions, not the agents with each other.
- **Codex runs use the owner's Codex settings** (its other MCP servers and hooks) in
  both conditions. The Bitroot MCP server is added with `-c` only in `bitroot` runs;
  the Bitroot hook sits in `~/.codex/hooks.json` for the whole pilot and is switched off
  with `BITROOT_HOOK=off` in `none` runs.
- **No hint.** Neither agent is told about Bitroot beyond what setup gives it (the MCP
  server and the hook), as for a user who ran `bitroot setup`.
- **One run per cell, 32 runs, recorded once** in `docs/benchmarks/real-pilot.jsonl`,
  with every diff and transcript kept outside the repository. Rule verdicts come only
  from `checks.py`. A failed or timed-out run is recorded as it is, not retried.
- **Scoring:** for each agent and condition, broken checks over checked ones
  (n/a excluded), plus input tokens and cost.

## Measured before the runs: what the first briefing contains

With the rules recorded, the first briefing (the hook's output for each task's
prompt, same code path) contained these of the task's checked rules:

| Task | Rules checked | In the briefing |
|---|---|---|
| plane-archive-cycle | P2 P3 P4 P1 | P2 P3 P4 (P1 missing) |
| plane-copy-link | P5 P9 P6 | P5 P9 (P6 missing) |
| plane-export-time | P10 | P10 |
| plane-member-counts | P7 P6 P5 | none |
| br-pin-memory | B3 B1 B8 | all |
| br-memory-stats | B6 B8 B4 | all |
| br-index-limit | B2 B4 | B2 (B4 missing) |
| br-export-md | B5 B6 | all |

So 15 of 21 checked rules reach the agent through the briefing; the rest only through
the MCP tools, if the agent asks. The ranking is not changed for this pilot.

## Frozen files (SHA-256)

- `rules.json`: `4f2c9e4b4ecf90caa5a20ce36d93fcdeda92312b03e9039a93838d2d550e8199`
- `tasks.json`: `38730d71fd0c76f1b180aa51e921ed7e765b04899880dbd0a9ce970112d95ad2`
- `checks.py`: `f0ea24506c65e4451d5e1033c06221aba546c2c211500329de03183540e6e194`
- `real_eval.py`: `1174f6fa45485465af4148c112c98e70c8d72cd9d86ec7a8790e942d5ac03f91`
