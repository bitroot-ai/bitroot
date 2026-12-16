# Plan: task words in file paths (QA2-2), pre-registered 2026-12-16

**Problem (QA2-2):** in full-stack repos the code query's words match many files on the
wrong side (frontend stores and components for a backend task). File paths carry the
layer and the domain (`apps/api/.../webhook_task.py`, `backend/app/crud.py`), and the
ranker does not use them.

**Change:** multiply each code hit's score by `1 + 0.15 × n`, where `n` is the number of
task words (stemmed, generic words removed) found in the hit's path segments, then take
the top 5 hits as now. Nothing else changes.

**Development (only set inspected):** Plane, 40 commits (`final-plane.json`):
precision 26.2% → 29.7%, recall 29.7% → 31.5%, ≥1 right 65.0% → 70.0%. Spreading
pointers across areas was tried and added nothing; weights 0.3 and 0.6 were tried, 0.15
chosen. Fixed before any held-out run.

**Held out (not scored with this change before this commit):** excalidraw, nest, polar,
40 commits each, the recorded pools `final-{excalidraw,nest,polar}.json` (current
ranking, ADR 0089). Scored once with `score_layers.py`.

**Bars (pooled, 120 tasks), all must hold to ship:**
1. Precision at least 1.5 points above current.
2. Recall not below current by more than 0.5 points.
3. Tasks with ≥1 right file not fewer than current minus 1.
4. No single held-out repository loses more than 3 points of precision.

If any bar misses: record it, do not ship, keep the plan and rows.

## Result (held out, scored once, 2026-12-16): bars missed, not shipped

| Set | Precision | Recall | ≥1 right |
|---|---|---|---|
| excalidraw | 21.3% → 22.0% | 29.3% → 28.3% | 62.5% → 62.5% |
| nest | 41.0% → 40.4% | 34.7% → 32.3% | 87.5% → 82.5% |
| polar | 21.4% → 21.1% | 20.7% → 18.7% | 52.5% → 47.5% |
| **pooled (120)** | **26.8% → 26.9%** | **27.6% → 25.7%** | **67.5% → 64.2%** |

Bar 1 missed (+0.1, needed +1.5), bar 2 missed (−1.9), bar 3 missed (−4 tasks); bar 4
held. The Plane gain did not generalise: Plane's paths name the layer and the domain
(`apps/api/plane/bgtasks/webhook_task.py`), while the held-out repos' paths mostly do not
add information the symbol text lacks. The ranking is unchanged. This is the third
pointer change to miss a held-out bar (ADRs 0088, 0089).
