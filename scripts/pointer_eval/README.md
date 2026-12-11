# Code-pointer replay (offline, no agent)

These scripts replay the first briefing's code hits, with their scores, for the tasks
of the second evaluation (`replay*.py`, `tasks_import.json`) and the first evaluation
(`rf_*.py`, `tasks_full.json`), using the current code. Each replay is scored against
the files the agents read and edited in the recorded Claude Code runs (`score.py`).
`patch_sim.py` simulates removing generic task words from the code query.

Run each script with `uv run python scripts/pointer_eval/<script>.py DIR`, where `DIR`
holds the clones and the output JSON. Then run
`python3 scripts/pointer_eval/score.py DIR/<file>.json`. The outputs are in
`docs/benchmarks/pointers/`, and the results are in `docs/TOKEN_EFFICIENCY_AUDIT.md`
(section 11).

`commits.py` builds tasks from real commits (the message is the task, the changed
files are the truth) for any repository with history. `score_commits.py` compares
pointer strategies at the briefing's limit of 5. Results are in section 12 of the
audit.
