# ADR 0026: Keep MCP tool definitions small

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

The agent benchmark (ADR 0024) found BitRoot added 26% to an agent's input tokens
(43% when the briefing was forced) with no measurable saving. Most of that is fixed:
an agent resends every connected tool's definition, and the server's instructions, on
every turn. BitRoot's 12 read tools came to 10,164 characters of definitions plus
1,556 of instructions, about 2,900 tokens per turn, roughly 26,000 tokens over the
benchmark's typical ten turns. A briefing, by comparison, costs about 800–1,000
tokens once.

About a third of the definitions was generated noise or unused flexibility:

- a `project` argument on 11 tools (about 2,200 characters), useful only when one
  server answers for several projects; agents start it for one;
- pydantic's `title` on every parameter and `anyOf [X, null]` + `default: null` for
  every optional one;
- long descriptions and instructions that restated each other.

## Decision

- **`project` and `list_projects` are opt-in:** offered only with
  `bitroot mcp --all-projects` (`build_server(all_projects=True)`). Without it the
  argument is hidden from the schema but still accepted, so callers that send it
  keep working.
- **Schemas are slimmed after registration** (`_slim_schemas`): titles removed,
  nullable unions collapsed. Arguments are still validated against the full
  signatures, so no constraint is lost.
- **Descriptions and instructions are shortened** to what an agent needs to choose a
  tool; the instructions name the two calls that matter (`retrieve_context` before a
  task, `analyze_change_impact` after edits) and how to read certainty.
- A test keeps the default definitions under 6,000 characters and free of titles,
  null unions and `project`.

## Evidence

| | before | after |
|---|---|---|
| tool definitions (characters) | 10,164 | 5,574 |
| server instructions (characters) | 1,556 | 652 |
| per-turn total (≈ tokens) | ≈ 2,900 | ≈ 1,560 (−47%) |

Agent runs: the 18 tasks of ADR 0024 re-run with the slim server (`bitroot` and
`forced` conditions, $3.30), compared with the original baseline runs. The baseline
was not re-run, so run-to-run noise is included.

| vs baseline (18 paired tasks) | input tokens | cost | turns | time | changed file touched |
|---|---|---|---|---|---|
| bitroot, before | +26% (higher 15/18, p=0.01) | −5% | −8% | −6% | 16/18 |
| bitroot, slim | +17% (higher 14/18, p=0.03) | −10% (higher 7/18, p=0.48) | −11% | −9% | 16/18 |
| forced, before | +43% (16/18) | +1% | −8% | −1% | 17/18 |
| forced, slim | +33% (16/18) | ±0% | −10% | −4% | 16/18 |

The first request's overhead fell from a median of +4,696 to +2,666 tokens. Over a
whole run the slim server read 7% fewer input tokens than before in both conditions.
BitRoot still adds input tokens with significance, and cost, turns and time show no
significant change (sign test). Mean recall of changed files was 0.41 (bitroot) and 0.46
(forced) against the baseline's 0.50, too few tasks to call it a difference.
Unprompted use of BitRoot fell from 5/18 runs to 3/18. The remaining overhead is the
briefing itself and what agents read after it, not tool definitions.

## Consequences

- Agents that need another project's index start the server with `--all-projects`.
- New tools must fit the budget the test enforces, or raise it deliberately.
