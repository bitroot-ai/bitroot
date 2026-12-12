# Dead-code demotion in briefing pointers: plan (written before held-out scoring)

2026-12-12. Development set: Plane, 40 commits after base 2f7941a17c (tip 0c7325d5a0).
Held out: excalidraw (base 178eca5828, tip 0d9da45cd4), nest (820d17a04c, bfebc75880),
polar (85ce8d7400, 1149fe2396); up to 40 commits each, never looked at before this note.

"Unreferenced": no relationship of any kind or resolution targets the symbol, and no
call or import anywhere is written with its name.

Plane result (current → ×0.5): precision 25.6% → 27.3%, recall 28.8% → 29.7%,
at least one right file 65.0% → 67.5%. 31 of 200 current pointers are unreferenced.

Choice fixed now: multiply an unreferenced symbol's score by 0.5.
Ship only if, pooled over the three held-out repositories, precision and "at least one
right" both rise and recall does not fall by more than 1 point. Otherwise record the
negative result and do not ship.

## Result (held out, 120 commits): not met, not shipped
Pooled current → ×0.5: precision 27.2% → 26.3%, recall 27.6% → 26.5%, at least one
right 67.5% → 67.5%. Polar worse at every factor. Unreferenced-looking code is often
called by frameworks (route handlers, injected services), so commits do edit it.

# Constants in briefing pointers: plan (written before scoring)
Parsers v5 index module-level UPPER_CASE constants (Python assignments, TS/JS `const`).
Same tasks and bases as above; current top 5 pointers compared with the v4 replay.
Ship if, pooled over the three held-out repos, precision and recall each fall by no more
than 1 point and "at least one right" does not fall. Also report how many tasks get a
constant pointer in a file the commit changed (the capability being added).
