# Phase 2 execution plan

Goal: find out whether developers we don't know can install, understand, trust and keep
using BitRoot on their own projects, while fixing what would stop them. Audit:
`PHASE_2_AUDIT.md`. Progress: `PHASE_2_PROGRESS.md`.

Effort is in focused working days for one engineer plus an agent. "Live" means it needs
agent usage (Claude Code from 2026-12-18; Codex from 2027-01-04).

## Priorities

| # | Task | Depends on | Effort | Acceptance | Tests |
|---|---|---|---|---|---|
| P1 | **QA2-5: reject unknown MCP arguments** with an error naming valid ones | — | 0.5 d | Unknown key → tool error listing valid arguments; every existing tool call in tests still works | New unit test per behaviour; full suite |
| P2 | **b22 on PyPI** (owner uploads wheel only), then `server.json` → b22 | owner 2FA | 0.2 d | `pip index versions bitroot` shows b22; registry lists b22; release commit recorded | `uv tool install bitroot==0.1.0b22` in a scratch HOME |
| P3 | **Tester quickstart + known limitations** (one page, `site/` and `docs/beta/`) | P2 nice-to-have | 1 d | A developer who has never seen BitRoot gets a briefing in < 10 min following only that page (dry-run by owner on a fresh machine user) | Scratch-HOME walkthrough recorded |
| P4 | **Recruitment opens** (program doc) | P3 | ongoing | 5 testers enrolled, each with a real repo | — |
| P5 | **Live QA task** (archive item, with/without BitRoot) | 2026-12-18 | 0.5 d | Rows recorded in `docs/benchmarks/`; QA2-1 fix confirmed or not | Scored diff per rule |
| P6 | **Covering tests in the briefing** | — | 2 d offline, 1 d live | Offline: briefing names ≥ 1 covering test for anchored edits; live: stale-test sessions fall vs the 5/6 baseline (pre-registered bar) | Unit tests; live session eval |
| P7 | **Pointer quality (QA2-2)** offline experiment on held-out commits | — | 3–5 d | Pre-registered: pointer precision on 120 held-out commits rises above 27% with no task in the tuning set; QA task not used for tuning | `scripts` held-out harness |
| P8 | **Complete-session token eval** for whichever of P6/P7 lands | live | 1–2 d | Reported both first-turn and session totals; no claim if the paired ratio's interval crosses 1 | Eval rows committed |
| P9 | **Release b23** with P1/P6 (and P7 if it passes) to site + PyPI together | P1, owner | 0.5 d | One version everywhere; checklist §F all ticked | Checklist |

## Dependencies

P3 → P4 → (7 days) → tester evidence. P2 and P9 need the owner. P5, P6-live, P8 need
agent usage. P1, P6-offline, P7 can start today.

## Risks

- **Recruiting is slow** (the real critical path). Mitigation: start P4 before the
  product is "ready"; every day of waiting is a day of no evidence.
- **Pointer work fails again** (ADRs 0088, 0089 show two misses). Mitigation: if P7
  misses its bar, ship fewer pointers (only above a confidence) rather than wrong ones,
  and say so.
- **Small samples** mistaken for proof. Mitigation: every report states n and the
  interval; see `PHASE_2_EVALUATION_PLAN.md`.
- **Owner bandwidth** for PyPI and outreach (credentials and personal accounts cannot be
  delegated).

## Testing requirements

Every code change: `uv run pytest`, `uv run ruff check .`, `uv run mypy` clean before
commit; a failing-first regression test for every bug fix. Live evaluations follow their
pre-registered plan; raw rows go in `docs/benchmarks/` and its README.

## F. Release readiness checklist (b22 now, every release after)

- [x] `pyproject.toml`, `bitroot.__version__`, installer `VERSION` agree (b22) — verified 2026-12-16
- [x] Installer wheel downloads (HTTP 200) and its SHA-256 matches — verified 2026-12-16
- [x] README installer version — fixed 2026-12-16
- [ ] PyPI has the same version — **owner**, wheel only, never the sdist
- [ ] `server.json` (MCP Registry) matches PyPI
- [ ] Release commit recorded (b22: `9fbf6c0`)
- [ ] Release notes: what changed, what is opt-in, known limitations
- [ ] Site claims match `docs/CLAIMS.md` and the scorecard (no new number without rows)
- [ ] Agent list on the site says "connected and checked", matching `CROSS_AGENT_VALIDATION.md`
- [ ] `build_testers.py` run, site deployed, live installer re-checked with curl

**PyPI publishing (owner):** `uv build --wheel` from the release commit, then
`uv publish dist/bitroot-<v>-py3-none-any.whl` with a project-scoped token. Longer
term: trusted publishing from GitHub Actions (one PyPI login to set up).

## Expected deliverables

The six Phase 2 docs; P1 and P6 code with tests; tester quickstart; recorded live QA
rows; held-out pointer report (pass or fail); b23 released in one version everywhere;
tester reports from ≥ 5 developers.

## Explicitly deferred

New features (including more learning sources after ADR 0098), new agents, desktop app,
team/billing, a cloud service, any token-saving claim against "no rules", site
redesign, Show HN / Product Hunt (owner decision), fundraising material beyond a
one-page evidence summary.

## Continuous lightweight workstreams (≤ 10% of time)

Positioning and site copy only when evidence changes; open-source repo kept in sync via
`make_public_copy.py`; competitive notes in docs, never naming competitors publicly;
privacy page (P3); pricing research only through the pre-payment ask after use
(RECRUITMENT.md).
