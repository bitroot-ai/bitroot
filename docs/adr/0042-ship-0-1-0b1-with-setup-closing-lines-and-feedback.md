# ADR 0042: Ship 0.1.0b1, with setup's closing lines and a feedback command

- **Status:** Accepted
- **Date:** 2026-12-07

## Context

The website's installer served `0.1.0.dev0`, built before the fixes merged on
2026-12-07: the lock-wait defect (a briefing or MCP read waited about 33 s and then
failed while another process wrote) and duplicate memories from two agents. The
version never changed, so a user could not tell whether they were current
(roadmap P1.2; `docs/beta/EXTERNAL_BETA_READINESS.md`, recommended fixes 1–4).

The same audit found three gaps in the install journey:

- Setup's output never said how to see the imported rules, add one or open the UI.
- The CLI never pointed to the feedback forms, and BitRoot has no telemetry.
- The site said "Python, TypeScript, JavaScript, Go" without saying that other
  languages are found by path only.

## Decision

1. **Version `0.1.0b1`** in `pyproject.toml` and `bitroot.__version__`. The wheel and
   `site/install.sh` are rebuilt with `scripts/build_installer.py`; the wheel stays
   out of git and is deployed with the site.
2. **Setup's closing lines.** Whenever setup succeeds, after any agent step, it lists:
   - `bitroot memory list` (the rules the agent will be briefed with);
   - `bitroot memory add` (record a rule);
   - `bitroot serve --open` (the browser UI);
   - `bitroot feedback`.
   They appear in `--json` as `next_steps` too.
3. **`bitroot feedback`** prints the feedback forms' address
   (`bitroot.FEEDBACK_URL`), the version, Python and platform lines to include, and
   asks for `bitroot doctor` output with a bug. `--open` opens the page in a browser.
   It sends nothing.
4. **Language support** is stated next to the install line on the home and setup
   pages, and `bitroot feedback` is listed in the docs.

## Verification

Done in isolation: a scratch `UV_TOOL_DIR`, `UV_TOOL_BIN_DIR` and `BITROOT_HOME`, with
the installer pointed at a local copy of the site (`BITROOT_INSTALL_BASE`). The user's
own tools and agent settings were not touched.

- A fresh install reports `bitroot 0.1.0b1`.
- Running the installer again upgrades in place.
- `setup --agent print` on a new git repository imports its CLAUDE.md and ends with the
  four lines above. `memory list`, `doctor` and `feedback` work from the installed
  command.
- The 20 cross-agent tests, including both lock-wait regressions
  (`test_the_hook_briefs_in_time_while_another_process_writes`,
  `test_mcp_reads_answer_while_another_process_writes`), pass against the installed
  package (Python 3.14, which uv chose).

After deploying, a fresh install from https://bitroot-delta.vercel.app also reported
`bitroot 0.1.0b1`. Not verified: a machine without uv; Linux.

## Consequences

- Each later release bumps the version and is rebuilt the same way.
- There is still no update check; a user re-runs the install line to upgrade.
- The briefing changes of ADR 0041 are in this wheel.
