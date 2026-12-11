# 0079 Notice lessons the agent discovers: failed, then fixed (capture Part B)

Date: 2026-12-10
Status: implemented, opt-in (`BITROOT_CAPTURE=notice`) until measured

## Context

Listening (ADRs 0076, 0077) saves rules a person states. Many lessons are never stated:
the agent finds them by failing. It runs `pytest`, gets "No module named bitroot", then
`uv run pytest` works; it runs `npm test` and learns the repo uses `pnpm`; a build fails
until `NEXT_PUBLIC_SITE_URL` is set. The next session pays for the same failures again,
in turns and tokens. The Stop-hook ask (ADR 0075) can catch some of these, but costs a
model call and missed 3 of 12 stated rules. Part B of `docs/CAPTURE_DESIGN.md` proposed
noticing them without a model; this ADR makes that concrete.

Claude Code's evaluation runs use `--no-session-persistence`, so there is no transcript
to read at Stop. Hooks see each tool call as it happens.

## Decision

1. **Record commands as they run.** A `PostToolUse` hook for the shell tool (`Bash` in
   Claude Code; the equivalents where other agents send one) appends one line per
   command to the session's file under `~/.bitroot/hook-sessions/`: the command,
   whether it failed (exit code, or the tool's error flag), and the last 300 characters
   of its error output. Nothing else, nothing leaves the machine. Commands containing a
   likely secret (the existing `refuse_secrets` check) are not recorded.

2. **At Stop, look for one pattern: failed, then fixed.** A failed command followed,
   within the next 5 commands, by a successful command that runs the same tool or
   target in another form:
   - same last word or script name (`pytest` → `uv run pytest`, `npm test` → `pnpm test`,
     `tsc` → `npx tsc -p tsconfig.json`);
   - or the same command with an added environment variable or flag
     (`npm run build` → `NEXT_PUBLIC_SITE_URL=x npm run build`).
   - or **the same command after a setup command** (amended 2026-12-10, see below):
     it failed, an install or sync command ran (`npm ci`, `npm install`, `pnpm install`,
     `uv sync`, `pip install -r`, `bundle install`, `go mod download`), and the same
     command then succeeded: "Run `npm ci` before `npx tsc`".
   Pairs where the fix was an edit to a source file in between are left out: that is a
   code bug, not a project fact. Identical reruns with nothing between are left out
   (flaky).

   **Failure** is read from the output, not only the exit code: agents pipe output
   through `tail`, which hides it. A command failed when the tool reports an error or
   its output shows a known failure sign ("command not found", "No module named",
   "Cannot find module", "error TS", "npm ERR!", a Python traceback, "# fail N" with N > 0,
   "This is not the tsc command").

3. **File a suggestion** (`SourceType.SYSTEM`, author `bitroot`, kind `instruction`):
   title "Run X as `Y`" (or "`Y` needs VAR set"), body with the error line that the
   wrong form gave, evidence the config file that explains it when one is obvious
   (`pyproject.toml`, `package.json`, `pnpm-lock.yaml`, `.env.example`). At most two per
   session; not filed again if a suggestion with the same title exists (as ADR 0077).

4. Opt-in with `BITROOT_CAPTURE=notice` (which also listens) until an evaluation passes;
   then on by default like listening. The hook installer adds `PostToolUse` for Claude Code.

## Not in this ADR

- Learning from code edits (a test that failed, then passed after an edit): needs the
  edit's meaning, which a pattern cannot judge. Left to the ask.
- Using a model to summarise sessions (ruled out by ADR 0002).
- Agents other than Claude Code are added only after its result, one at a time, each
  checked live as in the cross-agent validation.

## Measurement

`scripts/real_eval/CAPTURE3_PLAN.md`, frozen before the code: does the next session run
the right command first time, and does it cost fewer turns and tokens? This is the first
evaluation where BitRoot could show a token saving, not only a rule followed.

## Amendment, 2026-12-10 (before any code or scored run)

The CAPTURE3 pilot showed the commonest lesson is "run the setup command first": the
same command fails, an install runs, the same command works. The design as first written
treated identical commands as flaky and could not catch it. The setup-command rule and
the output-based failure signs were added after the pilot and after the plan's pairs
were frozen, but before the code and before any scored run. A lesson whose wrong form
gives no error (br3-cli: bare `bitroot` runs the installed release) is still not
noticed by this design; that pair is expected to show it.

## Status after building (2026-12-10)

Built in `src/bitroot/interfaces/notice.py`, tests in `tests/test_notice.py`. Replaying
the 12 CAPTURE3 pilot sessions through it (development data): it files the Portside
lesson in both ps3-test runs ("Run `npm install`, then `node --test out/test/*.test.js`
instead of `npm test`") and nothing in the other 10, which is right for them: in those
sessions the agent either got the command right first, never found a working form, or
edited code between attempts. Replaying also found that agents chain commands
(`ls node_modules; npx tsc`), which the first version missed; fixed before any run.
Known gaps: a wrong form that gives no error (bare `bitroot` running the installed
release) is not noticed; an unrelated edit between two attempts stops a lesson.
