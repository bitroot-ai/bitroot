# 0089 Index module-level constants; keep them, and unreferenced-code demotion, out of briefings

Date: 2026-12-12
Status: accepted (constants indexed for search; dead-code demotion rejected)

## Context

The scorecard rates "pointing to the right code" 4/10. Two named gaps were left after
ADR 0058 (query filter) and ADR 0071 (HTML pages): briefings point at dead code, and
text constants such as `PRICING` cannot be found at all, because the parsers record only
classes, functions and methods. Audit section 12 had found no better ranking at the same
briefing length on 76 held-out commits.

## Method (pre-registered, `scripts/pointer_eval/DEADCODE_PLAN.md`)

Offline commit benchmark, no agent: each later commit's message is the task, the files
it changed are the truth, the briefing's top 5 code hits are scored. Development: Plane
(40 commits). Held out, never inspected before scoring: excalidraw, nest, polar (40 each).
Bases and tips in `docs/benchmarks/pointers/bases.txt`. Bars were written before the
held-out runs.

## Results

Dead-code demotion (score ×0.5 when nothing refers to the symbol by any relationship or
by name): Plane +1.7 points precision; held out pooled precision 27.2% → 26.3%, recall
27.6% → 26.5%, at least one right 67.5% → 67.5%. **Bar missed.** On polar every factor
did worse: code that looks unreferenced is often called by a framework (route handlers,
injected services), and commits edit it.

Constants as briefing pointers (parsers v5): Plane precision 25.6% → 28.5%, at least one
right 65.0% → 70.0%; held out precision 27.2% → 27.0%, recall 27.6% → 27.9%, at least
one right 67.5% → **65.8%**. **Bar missed** (two tasks lost their only right file; polar
again). Constants reached a changed file in 10 of the 33 held-out tasks where they were
pointed at.

Constants indexed but kept out of briefings (implemented): held out precision 26.8%,
recall 27.6%, at least one right 67.5%; Plane 26.2%, 29.7%, 65.0%. Within the bar.

## Decision

- Python and TypeScript/JavaScript parsers (version 5) record module-level `UPPER_CASE`
  constants as `constant` symbols; the start of the value is the signature, so words in
  it (plan names, route paths, messages) are searchable through `search_code` and
  `bitroot search`.
- Briefings and context packages leave constants out of their code pointers.
- Change analysis ignores constant symbols, so editing a constant is still a module-level
  change that flags the module's importers (nothing records who reads a constant).
- Dead-code demotion is not shipped.

## Consequences

- `PRICING`-style values are findable on request, not pushed into every briefing.
- Pointer quality in briefings is unchanged (~27% precision, ~68% of tasks with at least
  one right file on held-out commits). The 4/10 stays: better pointers still need a
  signal other than text match and reference counts.
- Indexes re-parse Python and TS/JS files once (parser version bump).
- Go constants are not indexed (no Go repository in the benchmark).
