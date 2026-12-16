# BitRoot

**Your team's rules, briefed to every coding agent: only the ones that apply.**

![BitRoot setup, then a prompt: the agent is briefed with 3 of 5 team rules](docs/assets/demo.gif)

Say a rule once and BitRoot keeps it, with who said it, and briefs Claude Code, Codex,
Cursor and four other agents with the rules and code each task needs, instead of a
whole rules file every time. In our tests on two real repositories that kept rules
broken about the same as a full CLAUDE.md (7% vs 8%) with 46% fewer input tokens, and
used 2.6 times fewer tokens than a code-graph token-saving tool for similar accuracy
([benchmarks](docs/benchmarks/README.md); one-prompt tasks, ~300 rules, one model).
It runs on your machine: no account, no model in the core. `bitroot savings` shows how
much smaller your briefings were than your rules.

Source: https://github.com/bitroot-ai/bitroot (MIT). Website: https://bitroot-delta.vercel.app

Behind it is a local engineering memory that indexes the code, keeps team rules with
their provenance, learns from each task and shows what a change affects. This
repository contains that **Engineering Intelligence Core**.

> Status: Projects can be registered, scanned and parsed (Python, TypeScript,
> JavaScript, Go); relationships (imports, calls, inheritance, JSX renders, tests) are
> derived with explicit confidence; engineering memory is recorded with provenance and
> code-anchored freshness; code and memory are searchable and assembled into context
> packages for agents; git changes are analysed into changed symbols, dependents,
> related tests and memories to review. AI agents reach all of this through a local MCP
> server, local apps through a versioned HTTP API, and people
> through a browser UI served on this machine. No native desktop app yet.

## Install and set up

```bash
curl -LsSf https://bitroot-delta.vercel.app/install.sh | sh   # macOS and Linux
```

Already use [uv](https://docs.astral.sh/uv/)? BitRoot is on PyPI:

```sh
uv tool install bitroot-ai && bitroot setup   # or: pip install bitroot-ai
```

In a terminal, the installer then asks for your project folder (drag it in) and your
agent (or name it: `… | sh -s cursor`), and runs `bitroot setup` there. After that, start
Claude Code with `bitroot claude` in your project; plain `claude` gets BitRoot too. It also runs
`uv tool update-shell` if `bitroot` is not on your PATH (`BITROOT_NO_MODIFY_PATH=1`
skips that; `sh -s -- --no-setup` installs only). To set up by hand, or add an agent:

```bash
cd /path/to/your/project
bitroot setup                  # register, index, import CLAUDE.md/AGENTS.md rules and ADRs,
                               # and connect Claude Code (shows the command and asks first)
bitroot setup --agent codex    # connect Codex instead (codex mcp add; asks first)
bitroot setup --agent cursor   # also: gemini, copilot, windsurf, opencode (asks first)
bitroot setup --agent print    # settings for every agent and other MCP clients
bitroot claude                 # set up if needed, then start Claude Code with BitRoot
bitroot claude --continue      # other arguments go to claude
```

For Claude Code, `setup` also offers a **briefing hook** (asks first; `--no-hook` to
skip). It is added to Claude Code's user settings and runs `bitroot hook` on each
prompt: in a BitRoot project, the first real prompt of a session gets a briefing with
the relevant code and the team rules that apply, and later prompts get only rules not
given yet. Elsewhere, or with `BITROOT_HOOK=off`, it does nothing; on any error it stays
silent. `bitroot hook install` / `bitroot hook uninstall` add or remove it (a backup of
the settings file is kept). For Codex (`--agent codex`) the same hook goes into `~/.codex/hooks.json`
(`bitroot hook install --agent codex`); Codex runs it after you trust and enable it
in `/hooks`. Codex's MCP entry is user-wide and runs `bitroot mcp` without `-p`, so it
serves whichever project Codex is opened in (ADR 0033; checked with Codex CLI 0.174).

Other agents (ADR 0038, 0056): Gemini CLI, the GitHub Copilot CLI and Cursor get the
same per-prompt briefing (a `BeforeAgent` hook in `~/.gemini/settings.json`, a
`userPromptSubmitted` hook in `~/.copilot/hooks/bitroot.json`, a `beforeSubmitPrompt`
hook in `~/.cursor/hooks.json`); Windsurf and OpenCode get the MCP server only, whose
instructions tell the agent to call `retrieve_context` first (their prompt hooks cannot
add context). Setup adds one user-wide entry to each agent's MCP file, asks first and
keeps a backup. Each has been checked with the real agent
(`docs/CROSS_AGENT_VALIDATION.md`). MCP results that name files also end with the rules
anchored to them (ADR 0030). Rules in a briefing are chosen by what the request says
(ignoring words like "add" or "edit") and by their anchors to the code involved and
the modules it imports (ADR 0031).

The installer asks before installing uv if it is missing, downloads the package from
the website (current version: 0.1.0b22) and checks its SHA-256, and installs the `bitroot` command with
`uv tool install` (no sudo). Run the same line to upgrade; add `| sh -s -- --remove` instead of
`| sh` to uninstall (data in `~/.bitroot` is kept). From a clone, `./install.sh` installs
that checkout instead. Releasing: `uv run python scripts/build_installer.py`, then deploy
the site (ADR 0029).

`setup` is safe to re-run: it re-indexes only what changed and updates imported rules.
It reads the repository and never writes into it; Claude Code is connected with its
own `claude mcp add --scope local`, so the setting applies to that folder only and
stays out of the repository. With `--yes` it connects without asking. `bitroot claude`
does the same (quickly, when nothing changed) and then starts Claude Code in the project
root; run either from anywhere inside the repository. See ADR 0028.

## Try the MCP server on Glama

BitRoot's MCP server is listed on Glama: https://glama.ai/mcp/servers/bitroot-ai/bitroot. There you can browse its tools, check its quality score, and try it in the MCP Inspector before installing.

[![BitRoot MCP server on Glama](https://glama.ai/mcp/servers/bitroot-ai/bitroot/badge)](https://glama.ai/mcp/servers/bitroot-ai/bitroot)

## Feedback and bug reports

Open an issue at https://github.com/bitroot-ai/bitroot-feedback/issues/new/choose (forms for bug reports and feedback; issues are public, so describe private code rather than pasting it). `bitroot feedback` prints this link and the version lines to include. Include `bitroot doctor` output with a bug.

Tried it for a few days? `bitroot report --open` opens a *Tester report* with a counts-only summary filled in (files, languages, briefings and their speed, rules by source; no paths, names, prompts or code). Add what lagged, ratings and screenshots; testers who agree are listed at https://bitroot-delta.vercel.app/testers. Nothing is sent unless you submit the form.

## Community

Ask questions, share what BitRoot did on your code, and follow what is being built on Discord: https://discord.gg/HYMNETq5uN

## Quick start (from a clone, for development)

```bash
uv sync
uv run bitroot init            # register the current repository
uv run bitroot index           # scan + parse changed files (respects .gitignore)
uv run bitroot outline FILE    # symbols and imports extracted from a file
uv run bitroot status          # show the project containing the current directory
uv run bitroot projects        # list registered projects
uv run bitroot watch           # keep the index current while you work (Ctrl-C to stop)
uv run bitroot doctor          # check the index is consistent (--repair rebuilds derived data)
uv run bitroot routes          # HTTP endpoints in the code (FastAPI, Flask, Django, Express, Next.js, Go)
uv run bitroot log FILE        # a file's recent commits and the files usually changed with it
```

`index` reads only files whose size or timestamp changed (`--full` re-reads everything).
`watch` checks every 2 s and re-indexes only when the code changed; `serve --watch` does
the same inside the API server. See ADR 0013.

### Engineering memory

```bash
uv run bitroot memory add decision "Charge amounts in cents" \
    --body "Avoids float rounding; see PR 42" --tag billing \
    --symbol src/billing/service.py::PaymentService.charge
uv run bitroot memory list               # active memories, newest first
uv run bitroot memory list --review      # memories whose code changed, or that aged
uv run bitroot memory overlaps           # pairs that may conflict or repeat: compare them
uv run bitroot memory show <id>          # full detail, freshness and history
uv run bitroot memory verify <id>        # confirm it still holds (re-baselines anchors)
uv run bitroot memory add ... --severity high     # never dropped from a briefing for room
uv run bitroot memory add ... --scope database    # applies to a kind of change (or: every)
uv run bitroot memory add ... --supersedes <id>   # correct a memory, keeping history
uv run bitroot memory retract <id> --reason "..."  # withdraw it, keeping history
uv run bitroot memory import --dry-run   # preview importing AGENTS.md/CLAUDE.md and ADRs
uv run bitroot memory import             # import them; re-run to follow edits
uv run bitroot memory export -o mem.json # back up or share memories (owner-only file)
uv run bitroot memory load mem.json      # add the ones this project lacks (trust kept, never raised)
uv run bitroot memory suggestions       # what agents suggested, waiting for you (ADR 0034)
uv run bitroot memory approve <id>      # make one a memory (--verify to vouch for it too)
uv run bitroot memory reject <id> --reason "..."  # turn one down; kept with the reason
```

Before BitRoot upgrades an existing database, it keeps a copy in `backups/` beside it
(the last three); it refuses to upgrade if it cannot make one (ADR 0032).

`memory import` reads instruction files that agents already use (`AGENTS.md`,
`CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.windsurfrules`,
`.github/copilot-instructions.md`, `.cursor/rules/`) and decision records under
`docs/adr/` and similar folders. It never writes to them. Each `##` section becomes an
`instruction` memory and each active ADR a `decision`, labelled *asserted* (the file
says so; nobody verified it) and pointing back at its file and section. Re-running
supersedes changed sections and retracts removed ones. The browser UI has the same
flow (Memory → *Import from repo files*: preview, then import), and the HTTP API exposes
`POST /v1/projects/{id}/memory-import`, which previews unless sent `{"dry_run": false}`.
See ADR 0021.

A section that names the files it is about by their path from the project root
("Prices in `src/shop/prices.py` are integers in cents") is also anchored to them, up
to five, and is ranked far better in briefings. A section that names no file is
briefed as a rule about every change only if it talks about how changes are made
(tests, the changelog, commits, review, lint, style, type hints, CI); otherwise it is
matched by its words. A high-severity section that names no file and shares no word
with a task is not found, so name its file (ADR 0048).

### Search and context packages

```bash
uv run bitroot search "authentication flow"            # symbols, files and memories
uv run bitroot search "charge card" -k symbol --explain # why each hit ranked where it did
uv run bitroot context "add refunds to billing"         # markdown briefing for an agent
uv run bitroot context "..." --format json --max-code 12
```

Ranking is bm25 text relevance plus structural adjustments. Code in files that
changed often in recent commits is boosted by up to 50%, and `--explain` shows
"changed in N recent commit(s)" when that applied (ADR 0020). Whole files are
matched on every word they use, scored by how rare each word is in the project, so
large central files are not ranked down for their size (ADR 0025).

### Relationships

```bash
uv run bitroot graph deps src/orders.py                       # what a file uses
uv run bitroot graph dependents src/billing.py::PaymentService.charge -d 2
uv run bitroot graph tests src/billing.py                     # tests that reach it
uv run bitroot graph path src/orders.py src/billing/money.py  # how two things connect
uv run bitroot graph stats                                    # hubs, packages, cycles
```

Every link says how it was established and whether it is `resolved` (followed from
the code) or `inferred` (a heuristic, e.g. naming convention); `--resolved-only`
hides the inferred ones. Dependents are candidates a change could affect, not a
claim that they will break.

### Changes and impact

```bash
uv run bitroot changes                 # working tree (incl. untracked) vs HEAD
uv run bitroot changes --staged        # what is about to be committed
uv run bitroot changes HEAD            # one commit vs its parent
uv run bitroot changes main...feature  # a branch since it diverged
uv run bitroot changes HEAD~3..HEAD -d 3 --resolved-only --json
```

The report lists changed symbols (added, modified, deleted, signature changes),
*known dependents* (one resolved link away), *potentially affected* code (further, or
through inferred links or name matches), related tests and memories anchored to the
changed code. These are places to check, not predicted failures. Git is only read.

### AI agents (MCP)

```bash
uv sync --extra mcp                    # the MCP SDK is an optional dependency
uv run bitroot mcp -p /path/to/project # stdio server; read-only
uv run bitroot mcp -p . --allow-writes # also: suggest memories, refresh the index
uv run bitroot mcp -p . --all-projects # tools may query other registered projects
```

To use it from Claude Code, add it to the project's `.mcp.json` (or run
`claude mcp add bitroot -- /abs/path/to/.venv/bin/bitroot mcp -p /abs/path/to/project`):

```json
{
  "mcpServers": {
    "bitroot": {
      "command": "/abs/path/to/BitRoot/.venv/bin/bitroot",
      "args": ["mcp", "-p", "/abs/path/to/project"]
    }
  }
}
```

Read tools: `retrieve_context`, `search_code`, `retrieve_memory`, `get_relationships`,
`analyze_change_impact`, `get_project_structure`, `get_architecture`,
`get_file_outline`, `get_file_history`, `list_http_routes`, plus `rate_context`. Agents
resend tool definitions on every turn, so they are kept small (about 1,400 tokens;
ADR 0026); `--all-projects` adds `list_projects` and a `project` argument to every
tool. With `--allow-writes`: `record_engineering_memory` and `refresh_index`. An
agent's memory is a **suggestion** until a person approves it: agents and briefings
do not see it before then (ADR 0034). Review with `bitroot memory suggestions`, then
`bitroot memory approve <id> [--verify]` or `reject <id> --reason "..."`, or on the
UI's Memory tab. Approved memories stay labelled as the agent's and `asserted` unless
you also verify them. `bitroot memory policy record --kind bug` lets agents record
that kind directly in this project; `bitroot memory policy` shows the current policy.
Calls without an agent name are refused. Nothing is sent anywhere: the server talks only to the agent
that launched it.

**Learning from your prompts.** When you tell an agent a standing rule ("every API
route must report errors with Sentry"), the prompt hook saves it as a suggestion, with
no model call (ADRs 0076, 0077). Approve it once and every later session, with any
agent, is briefed on it. In a pre-registered test on four such rules, the next session
broke the rule 0 of 12 times with the approved memory and 11 of 12 without it, at no
measurable token cost. `BITROOT_CAPTURE=off` turns this off; `BITROOT_CAPTURE=ask`
instead asks the agent at the end of an editing session what it learned (ADR 0075).

### Browser UI and local HTTP API

```bash
uv sync --extra api
uv run bitroot serve --open            # UI at http://127.0.0.1:8765/, API at /v1
TOKEN=$(uv run bitroot serve --show-token)
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8765/v1/projects
```

Endpoints follow the blueprint's groups: projects, indexing, codebase (structure,
outline, search), context, relationships, memory (add, list, verify, retract) and
changes. The OpenAPI schema is at `/v1/openapi.json`. Every request except
`/v1/health` needs the token in `$BITROOT_HOME/api-token`; requests addressed to any
host other than localhost are refused. See ADR 0011.

The UI (`--open`, or the link `serve` prints) shows each project's index and
architecture, briefs you on a task, explores what uses what, records and reviews
memories, analyses your git changes, and gives the exact MCP setup for your agent.
It is static files served by the API with a strict Content-Security-Policy and no
external requests. See ADR 0012. With `serve --watch` the page shows that the index is
being watched and refreshes the overview when files change; `POST …/index` runs in the
background (`202`; add `?wait=true` for the finished run) and `GET /v1/activity` reports
progress.

Search is lexical (SQLite FTS5 + BM25, identifier-aware, stemmed) with explainable
trust factors; no models or embeddings. It covers declarations (names, signatures,
docstrings, imports) and the words used inside code and Markdown files (ADR 0015). A context package lists the relevant code as
pointers (path, lines, signature, docstring), the memories that matched the task or are
anchored to that code, and warnings when the index or memories may be out of date.

Memories are never edited or deleted in place. Agents should pass `--source agent
--author <agent-name>`; their memories start as `asserted`, not `verified`.

Every command accepts `--json` for scripts and AI agents.

BitRoot stores its data in `~/.bitroot` by default. To keep it elsewhere (for example on
an external SSD):

```bash
export BITROOT_HOME="/Volumes/<your-ssd>/bitroot-data"
```

BitRoot never writes into the repositories it analyses.

### Context history and ratings

Every context package (CLI `context`, API, MCP `retrieve_context`, the UI's "Brief me")
is logged locally with references to what it returned, never file contents, so you can
rate whether it helped:

```bash
uv run bitroot history                   # recent briefings with their ids
uv run bitroot history rate <id> useful  # or: partly, not_useful (--note "missed the tests")
uv run bitroot history quality           # counts, ratings and median time
uv run bitroot history sessions          # MCP agent sessions seen
```

Agents rate through the MCP tool `rate_context`; the UI shows rating buttons under each
briefing. `BITROOT_HISTORY=off` stops recording. See ADR 0017.

### Acceptance test

```bash
uv run bitroot acceptance ~/code/repo-a ~/code/repo-b   # add --json for the full metrics
```

Runs the blueprint's first acceptance test on each repository: it indexes the repository,
checks the index against `git ls-files` and the bytes on disk, checks sampled
relationships against the source text, records a memory and retrieves it after a
restart, and checks that an edit flags anchored knowledge. Retrieval is measured
against the repository's own commits and compared with a grep baseline. The
repositories are only read, and the test's data goes to a temporary folder. Results
and known gaps are in ADR 0014.

### Agent benchmark

```bash
uv run python scripts/agent_bench.py select ~/code/repo --n 12 --min-files 3 --work /tmp/bench
uv run python scripts/agent_bench.py run --work /tmp/bench --conditions baseline,bitroot,forced
uv run python scripts/agent_bench.py report --work /tmp/bench
```

Replays real past commits as tasks for Claude Code (headless; needs `claude` signed
in) with and without BitRoot's MCP server, each in a throwaway worktree at the
commit's parent, and compares cost, tokens, turns, time and which files were edited.
Runs use your Claude plan or API credit. First results (no measurable benefit yet,
+26% input tokens) are in ADR 0024; with smaller tool definitions the overhead is +17%
(ADR 0026).

### Memory benchmark

```bash
uv run python scripts/memory_bench.py run --work /tmp/mbench --reps 2
uv run python scripts/memory_bench.py report --work /tmp/mbench
```

Eight tasks on a small fixture service each tempt Claude Code to break one of 20 team
rules; every task runs with the rules nowhere, in `docs/`, in `CLAUDE.md`, as BitRoot
memories, and as BitRoot memories with the briefing forced. Scoring is deterministic.
First results (ADR 0027): rules written down were kept every time they were read;
`CLAUDE.md` did as well as a forced BitRoot briefing and cost less; BitRoot as an
optional tool was rarely called and did not help.

### Real-repository evaluation: BitRoot against a rules file

**Second evaluation (rules imported by `bitroot setup`, 0.1.0b3).** It was
pre-registered, with 288 Claude Code runs on Plane and BitRoot, 16 new tasks and 70
rule checks (plan `scripts/real_eval/IMPORT_PLAN.md`, results
`docs/benchmarks/real-import.md`, ADR 0050). Each team's rules were imported from
`CLAUDE.md`, and Claude Code was told not to load the file.

- **At about 300 rules, BitRoot was not worse than the same rules in `CLAUDE.md`:**
  - 7.2% of checked rules broken, against 8.3%;
  - a difference of −1.1 points, with a one-sided 95% upper bound of +1.3 against a bar
    of +5;
  - 46% fewer median input tokens.
- **With 10 rules, "not worse" was not shown:** 8.5% against 6.0% (upper bound +6.0),
  with no token saving.
- With no rules, 25.9% were broken.
- **Limits:**
  - Claude Code only, on two repositories;
  - the rules name their files (all but one checked rule);
  - the rules are the first evaluation's, which shaped the retrieval changes since;
  - in 7 of 96 runs the agent read some of `CLAUDE.md` itself, though removing those
    runs does not change the result.

**First evaluation (rules added directly, before 0.1.0b3).** A pre-registered
evaluation on Plane and on BitRoot itself (240 Claude Code runs, 16 tasks, 58 rule checks; plan `scripts/real_eval/FULL_PLAN.md`, results
`docs/benchmarks/real-full.md`, ADR 0040). **The claim that BitRoot's briefing keeps an
agent to a team's rules as well as a rules file does was not supported.** With about
300 rules, 22.5% of checked rules were broken with BitRoot and 2.8% with the same rules
in `CLAUDE.md`; with 10 rules, 19.6% and 3.5%. Most of the gap is one rule ("every
feature gets tests") that rarely reached the briefing, and rules dropped by the
briefing's caps. BitRoot used about half the input tokens of the 300-rule `CLAUDE.md`,
but at that higher rate of broken rules, so this is not a saving.

That evaluation, and every offline recall measurement before ADR 0048, added rules
directly with their files, not through `bitroot setup`'s import. Measured on the import
path, briefings from imported rules were far worse before 0.1.0b3: on seven recall sets
at ~300 rules, the target rule was found for 27 of 56 tasks (51 when added directly)
and no rule about every change was shown. With 0.1.0b3 it is 40 of 56 when sections
name their files and 39 of 56 when none do; high-severity rules that name no file
fell from 24 to 19 of 29 (ADR 0048).

## Development

```bash
uv run pytest                  # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy                    # strict type checking
```

See [docs/architecture.md](docs/architecture.md) and [docs/adr/](docs/adr/) for the
architecture and the decisions behind it.

## License

MIT. See [LICENSE](LICENSE).
