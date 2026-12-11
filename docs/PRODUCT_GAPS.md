# Product gaps

Audit of 2026-12-04: what a developer cannot do yet, judged against the brief
("one shared engineering brain for developers, AI agents and teams") and against a
complete daily workflow. Browser UI findings come from reading
`interfaces/api/ui/app.js` and comparing it with the API in `interfaces/api/app.py`.
The UI was not driven live in this audit, because benchmark runs were using the
shared environment.

## Browser UI against the workflow

| Workflow | In the UI | Gap |
|---|---|---|
| Project management | Add a project (sidebar "+"), list projects, re-index | Cannot remove, rename or move a project (no API either) |
| Indexing status | Overview: last run, counts, live activity polling (`pollActivity`) | No view of `doctor` findings or repair, though the API has `/projects/{id}/doctor` |
| Codebase exploration | Code tab: file outline, history, routes; overview: structure and architecture summary | No file tree browser; search only through the Ask tab |
| Engineering memory | Memory tab: list, add, verify, retract, import preview, overlaps | No supersede (edit) action; no filter by author or agent; no export |
| Relationship visualisation | Code tab lists dependents and dependencies (`/relationships`); overview lists relationship counts by kind | **No graph or diagram**; no "path between two symbols" view, though the API has `/relationships/path` |
| Context retrieval | Ask tab: briefing for a task, rating buttons | No history of past briefings or quality view (API: `/context-queries`, `/context-quality`) |
| Change-impact reports | Changes tab: analyse working tree, staged or a commit range | No link from an impact item to its memory or test in the code view (partial) |
| Agent integration management | Agents tab: copyable `claude mcp add` command and a `.mcp.json` snippet, tool list | **Out of date**: no `bitroot setup`/`bitroot claude`, no hook status, no Codex, says "uv sync --extra mcp" (the installer already includes it); no list of agent sessions (API: `/sessions`); cannot see whether an agent is connected |

Usability problems seen in the code:

- The agents tab gives commands that differ from the documented setup path (README,
  site), so users get two answers.
- Memory provenance is shown, but there is no way to review agent-recorded memories as a
  queue. Agent memories need a person's verification by design, so this blocks the
  shared-memory story.
- No onboarding state: a new user with no projects sees an empty sidebar and the "+"
  button, with no pointer to `bitroot setup`.

## Product-level gaps

| Gap | Why it matters | Evidence |
|---|---|---|
| BitRoot does not yet beat a CLAUDE.md file | With 20 rules it matches CLAUDE.md (0/16 broken) at about the same cost; it does not save tokens (+33% input, cost unchanged) | ADR 0027, 0030 |
| Memory retrieval at scale | With 300 rules the needed rule reaches the briefing in 6/8 tasks (4/8 before ADR 0031). Held-out set 1: 6/8, 61% of rules shown do not apply (ADR 0035). After concern matching, held-out set 2: 5/8, about 70% do not apply; misses are rules on imported modules and tasks that share no words with the rule (ADR 0036). Ranking rules that match the task above rules that only share its file: development sets 43/48 (was 40/48), real pilot 14/21 (was 15/21); third held-out set: 7/8 at 38 and 294 rules (the ranking before also 7/8), about 63% of rules shown do not apply (ADR 0039) | `memory_bench.py recall`, `recall_eval.py` |
| Getting rules in | Rules come from typing them or importing files; nothing captures them from code review or agent corrections | `services/memory_import.py` only reads files |
| Agents cannot suggest memories by default | Setup connects read-only; suggestions need approval (ADR 0034), so a setup option for writes is now safe to add | `interfaces/cli/setup.py:73` `server_args` |
| Codex and other agents | Codex checked with the real CLI (ADR 0033). Cursor, Gemini CLI, Copilot CLI, Windsurf, OpenCode set up by `bitroot setup --agent NAME` (ADR 0038, 0056) and checked with the real agents | Windsurf and OpenCode get no automatic briefing (their prompt hooks cannot add context), only MCP instructions; Copilot in VS Code is not set up; whether agents other than Claude Code and Codex follow the rules is unmeasured |
| Team sharing | One local database per machine; export and load from the CLI (ADR 0032), no sync | `bitroot memory export`, `load` |
| Distribution | macOS and Linux installer only; not on PyPI; no public source | `scripts/installer/install.sh.in` |
| Larger repositories | Unmeasured above ~5k files | IMPLEMENTATION_STATUS |
| Desktop app | Deferred by the brief until workflows are proven | brief §9 |
