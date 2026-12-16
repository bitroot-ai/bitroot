# Plan: confidence cutoff for pointers (QA2-2 fallback), pre-registered 2026-12-16

**Aim:** fewer wrong pointers, so the ones shown are worth reading. Not a fix for the
wrong-layer ranking (LAYERS_PLAN.md missed its bars).

**Change:** of the briefing's top 5 code hits, keep only those scoring at least
**0.7 ×** the top hit's score. The top hit is always kept.

**Development (Plane, 40 commits, only set inspected):** cutoffs 0.5–0.9 tried.
At 0.7: files per briefing 3.15 → 2.35, precision 26.2% → 33.0%, recall 29.7% → 27.9%,
≥1 right 65.0% → 62.5% (1 task), wrong files per briefing 2.32 → 1.57.

**Held out:** excalidraw, nest, polar (`final-*.json`, 120 commits), scored once with
`score_gate.py`.

**Bars (pooled), all must hold to ship:**
1. Precision at least 4 points above no cutoff.
2. Wrong files per briefing down at least 20%.
3. Recall down at most 3 points.
4. Tasks with ≥1 right file: at most 3 fewer (of 120).

## Result (held out, scored once, 2026-12-16): bars 3 and 4 missed, not shipped

| Set | Files | Precision | Recall | ≥1 right | Wrong files per briefing |
|---|---|---|---|---|---|
| excalidraw | 3.17 → 1.88 | 21.3% → 28.0% | 29.3% → 22.8% | 25 → 20 | 2.50 → 1.35 |
| nest | 2.62 → 1.88 | 41.0% → 50.7% | 34.7% → 30.6% | 35 → 34 | 1.55 → 0.93 |
| polar | 3.62 → 3.23 | 21.4% → 22.5% | 20.7% → 19.3% | 21 → 19 | 2.85 → 2.50 |
| **pooled (120)** | **3.14 → 2.33** | **26.8% → 31.5%** | **27.6% → 24.0%** | **81 → 73** | **2.30 → 1.59** |

Bar 1 held (+4.7 points), bar 2 held (−31% wrong files), bar 3 missed (−3.6 points,
allowed −3), bar 4 missed (8 tasks lost their only right file, allowed 3). On
excalidraw the right file is often a low-scoring hit, so the cutoff removes it. The
ranking is unchanged.
