"""Token-savings evaluation (ADR 0080). Plan: scripts/real_eval/SAVE_PLAN.md.

Reuses the import evaluation's runner (real_eval_import.py) unchanged in its tasks,
rules, checks, prompt and pinned agent, and changes only what the plan changes:

- Bitroot is the 0.1.0b15 wheel (SHA-256 below), put at WORK/bitroot-0.1.0b15-...whl;
- two conditions, both on the large rule set with CLAUDE.md imported and excluded from
  the agent's context: ``bitroot`` (today's behaviour) and ``bitroot-save``
  (``BITROOT_SAVE=on`` and the tool hooks ``bitroot hook install --tools`` adds);
- the agent also gets Bitroot's MCP tools in both, as in the import evaluation.

    uv run python scripts/real_eval_save.py run --work DIR --out FILE   # installs, stops
    DIR/tool/bitroot/bin/python scripts/real_eval_save.py run --pilot --work DIR --out FILE
    DIR/tool/bitroot/bin/python scripts/real_eval_save.py run --work DIR \\
        --out docs/benchmarks/real-save.jsonl
    DIR/tool/bitroot/bin/python scripts/real_eval_save.py report FILE
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_eval_import as imp

WHEEL = "bitroot-0.1.0b15-py3-none-any.whl"
WHEEL_SHA256 = "83800f11445df6a717ce97f4d1db9f14655a4633fab93228b2279d765414a664"
SAVE = "bitroot-save"
HOOK = "bitroot-hook"  # the prompt hook only, no MCP server (HOOKONLY_PLAN.md)
CELLS = (("large", "bitroot"), ("large", SAVE))
HOOK_CELLS = (("large", "bitroot"), ("large", HOOK))
GUARD_TEXT = "earlier in this session and it has not changed"

imp.WHEEL = WHEEL
imp.WHEEL_PATH = "dl/not-deployed/" + WHEEL  # not on the site: taken from WORK
imp.WHEEL_SHA256 = WHEEL_SHA256
imp.WHEEL_URL = "file:///nonexistent"  # never fetched: the wheel must be in WORK
imp.BITROOT_VERSION = "0.1.0b15"
imp.CELLS = CELLS
imp.BITROOT_CONDITIONS = ("bitroot", SAVE, HOOK)
imp.SEED = 20261210

_frozen_run_claude = imp.run_claude


def run_claude(tree: Path, task: dict[str, Any], condition: str, link: dict[str, Any] | None,
               log: Path) -> dict[str, Any]:  # fmt: skip
    """The import runner's agent command; for ``bitroot-save`` the tool hooks are added
    and BITROOT_SAVE=on reaches the hook and the MCP server."""
    if condition == HOOK and link is not None:
        os.environ["BITROOT_NO_MCP"] = "1"
        try:
            return _frozen_run_claude(tree, task, "bitroot", link, log)
        finally:
            os.environ.pop("BITROOT_NO_MCP", None)
    if condition != SAVE or link is None:
        os.environ.pop("BITROOT_SAVE", None)
        return _frozen_run_claude(tree, task, "bitroot", link, log)
    server = dict(link["server"])
    server["env"] = {**(server.get("env") or {}), "BITROOT_SAVE": "on"}
    saving = {**link, "server": server, "tool_hooks": True}
    os.environ["BITROOT_SAVE"] = "on"
    try:
        return _frozen_run_claude(tree, task, "bitroot", saving, log)
    finally:
        os.environ.pop("BITROOT_SAVE", None)


imp.run_claude = run_claude

# The frozen command builder adds only the UserPromptSubmit hook; wrap json.dumps of the
# settings so a link marked ``tool_hooks`` also gets PreToolUse / PostToolUse entries.
_dumps = json.dumps


def _settings_dumps(value: Any, *args: Any, **kwargs: Any) -> str:
    if os.environ.get("BITROOT_NO_MCP") and isinstance(value, dict) and "mcpServers" in value:
        value = {"mcpServers": {}}  # briefing-only: the agent gets no BitRoot tools
    hooks = value.get("hooks") if isinstance(value, dict) else None
    if os.environ.get("BITROOT_SAVE") == "on" and isinstance(hooks, dict):
        [entry] = hooks["UserPromptSubmit"]
        command = entry["hooks"][0]["command"]
        hook = {"type": "command", "command": command, "timeout": 30}
        hooks["PreToolUse"] = [{"matcher": "Read", "hooks": [hook]}]
        hooks["PostToolUse"] = [{"matcher": "Read", "hooks": [hook]}]
    return _dumps(value, *args, **kwargs)


imp.json = type(sys)("json_for_save")
imp.json.__dict__.update(json.__dict__)
imp.json.dumps = _settings_dumps  # type: ignore[attr-defined]


def mechanism(log: Path) -> dict[str, int]:
    """Guard refusals, Read calls and read_symbol calls in one transcript."""
    out = {"refused": 0, "reads": 0, "read_symbol": 0}
    if not log.exists():
        return out
    for line in log.read_text(errors="replace").splitlines():
        if GUARD_TEXT in line:
            out["refused"] += line.count(GUARD_TEXT)
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = block.get("name", "")
                out["reads"] += name == "Read"
                out["read_symbol"] += name.endswith("read_symbol")
    return out


def report(path: Path, logs: Path | None) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    other = HOOK if any(r["condition"] == HOOK for r in rows) else SAVE
    rows = [r for r in rows if not r.get("limit_hit")]
    by = {(r["task"], r["rep"], r["condition"]): r for r in rows}
    pairs = [(by[(t, rep, "bitroot")], by[(t, rep, other)])
             for (t, rep, c) in by if c == "bitroot" and (t, rep, other) in by]  # fmt: skip
    ratios = [s["input_tokens"] / b["input_tokens"] for b, s in pairs if b.get("input_tokens")]
    print(f"pairs {len(pairs)}")
    if ratios:
        print(f"median input-token ratio {other}/bitroot {statistics.median(ratios):.3f}")
    for cond in ("bitroot", other):
        rs = [r for r in rows if r["condition"] == cond]
        failed = sum(1 for r in rs if r.get("tests") and r["tests"].get("failed"))
        cost = sum(r.get("cost_usd") or 0 for r in rs)
        turns = statistics.median([r.get("turns") or 0 for r in rs]) if rs else 0
        first = statistics.median([r.get("first_input_tokens") or 0 for r in rs]) if rs else 0
        print(f"{cond:13} runs {len(rs):3}  broken {sum(r['broken'] for r in rs):3}  "
              f"tests-failed runs {failed:2}  cost ${cost:.2f}  turns {turns}  "
              f"first {first:.0f}")  # fmt: skip
    if logs:
        totals: dict[str, dict[str, int]] = {}
        for r in rows:
            name = f"{r['task']}-{r['arm']}-{r['condition']}-r{r['rep']}"
            got = mechanism(logs / f"{name}.jsonl")
            t = totals.setdefault(r["condition"], {})
            for k, v in got.items():
                t[k] = t.get(k, 0) + v
        for cond, t in totals.items():
            print(f"{cond:13} " + "  ".join(f"{k} {v}" for k, v in t.items()))


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--reps", type=int, default=3)
    r.add_argument("--pilot", action="store_true")
    r.add_argument("--hook-only", action="store_true", help="HOOKONLY_PLAN.md conditions")
    s = sub.add_parser("report")
    s.add_argument("file", type=Path)
    s.add_argument("--logs", type=Path)
    a = p.parse_args()
    if a.cmd == "report":
        report(a.file, a.logs)
        return
    if a.hook_only:
        imp.CELLS = HOOK_CELLS
    if a.pilot:
        imp.run(a.work, a.out, 1, set(imp.PILOT_TASKS), "exploratory")
    else:
        imp.run(a.work, a.out, a.reps, None, "confirmatory")


if __name__ == "__main__":
    main()
