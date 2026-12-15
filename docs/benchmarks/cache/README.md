# Where the session tokens go (2026-12-12)

Question (dev.to comment): are the rules file's extra input tokens mostly cache reads,
so the bill gap is smaller than the token gap?

Source: the raw Claude Code logs of the session evaluation (`session.jsonl`, 36 Plane and
BitRoot sessions without CodeGraphTool), field `modelUsage` of each run's result, summed per
4-prompt session. Medians over 12 sessions per condition. No new runs.

| Condition | Uncached input | Cache reads | Cache writes (1h) | Output | Reported cost |
|---|---|---|---|---|---|
| No rules | <100 | 3.00M | 0.18M | 47.3k | $1.48 |
| Rules file | <100 | 4.19M (+40%) | 0.26M (+44%) | 55.4k | $1.99 (+34%) |
| BitRoot | <100 | 3.10M (+3%) | 0.22M (+22%) | 53.4k | $1.72 (+16%) |

Findings:
- Nearly all input is cache reads, as the commenter expected.
- The bill gap still holds (+34% for the rules file) because cache writes grow as much as
  reads, and 1-hour cache writes cost more than plain input.
- Our rows' `input_tokens` (median 1.68M for the rules file) undercount Claude Code's own
  per-run totals (4.19M reads alone). The ratios agree (+36% vs +40%), so earlier
  conclusions stand, but absolute token figures in `session.jsonl` should be read as a
  relative measure. Cost (`cost_usd`) is Claude Code's own figure.
