"""Edit-time reminders pilot: the Plane half of the long-session evaluation, run on the
current BitRoot build with and without reminders before edits. Plan:
real_eval/REMIND_PLAN.md (ADR 0092).

Reuses the session evaluation's tasks, rules, checks, prompt, model and pinned Claude
Code unchanged; both arms use the current checkout. Only the remind arm adds the
PreToolUse hook on edits and BITROOT_REMIND=on.

    uv run python scripts/real_eval_remind.py smoke --work S --out FILE
    uv run python scripts/real_eval_remind.py run --work S --out FILE
    uv run python scripts/real_eval_remind.py report FILE
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))

ROOT = Path(__file__).resolve().parent.parent
ARMS = ("plain", "remind")
EDITS = "Edit|Write|MultiEdit"
SESSIONS = ("plane-a", "plane-b")
REPS = 3


def install_current(work: Path) -> str:
    """Install this checkout as a uv tool in ``work``; returns the ``bitroot`` path."""
    tool, bin_dir = work / "tool-current", work / "tool-current-bin"
    env = os.environ | {"UV_TOOL_DIR": str(tool), "UV_TOOL_BIN_DIR": str(bin_dir)}
    subprocess.run(
        ["uv", "tool", "install", "--force", "--reinstall", f"bitroot[mcp,api] @ {ROOT}"],
        env=env, check=True, capture_output=True,
    )  # fmt: skip
    return str(bin_dir / "bitroot")


def with_edit_hook(original: Any) -> Any:
    """Wrap the session runner's agent command to add the PreToolUse hook on edits."""

    def cmd(imp: Any, tree: Path, prompt: str, condition: str, link: Any, config: Path,
            session_id: str, first: bool) -> list[str]:  # fmt: skip
        out = list(original(imp, tree, prompt, condition, link, config, session_id, first))
        at = out.index("--settings") + 1
        settings = json.loads(out[at])
        hook = {"type": "command", "command": link["hook"], "timeout": 30}
        settings["hooks"]["PreToolUse"] = [{"matcher": EDITS, "hooks": [hook]}]
        out[at] = json.dumps(settings)
        return out

    return cmd


def reminders_in(log: Path) -> int:
    """Reminders the hook returned (hook_response events), not echoes of them."""
    if not log.exists():
        return 0
    count = 0
    for line in log.read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        output = event.get("output") if event.get("subtype") == "hook_response" else None
        count += bool(output) and "BitRoot reminder before editing" in str(output)
    return count


def run(work: Path, out: Path, smoke: bool = False) -> None:
    import real_eval_save as save
    import real_eval_session as rs

    imp = save.imp
    imp.full.pin_claude(work)
    exe = install_current(work)
    version = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()  # fmt: skip
    rules = imp.load_rules()
    chains = rs.sessions(imp.tasks())
    plain_cmd = rs.agent_cmd
    done: set[tuple[str, str, int]] = set()
    if out.exists():
        rows = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
        counts: dict[tuple[str, str, int], int] = {}
        for r in rows:
            if not r.get("limit_hit"):
                key = (r["session"], r["arm"], r["rep"])
                counts[key] = counts.get(key, 0) + 1
        done = {k for k, n in counts.items() if n >= 4}
        keep = [r for r in rows if (r["session"], r["arm"], r["rep"]) in done]
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep))
    plan = (
        [(1, "plane-a", "remind")]
        if smoke
        else [
            (rep, name, arm)
            for rep in range(1, REPS + 1)
            for name in SESSIONS
            for arm in (ARMS if (rep + SESSIONS.index(name)) % 2 else ARMS[::-1])
        ]
    )
    for rep, name, arm in plan:
        if (name, arm, rep) in done:
            continue

        remind = arm == "remind"
        rs.agent_cmd = with_edit_hook(plain_cmd) if remind else plain_cmd
        os.environ.pop("BITROOT_REMIND", None)
        if remind:
            os.environ["BITROOT_REMIND"] = "on"
        part = out.with_suffix(".part")
        part.unlink(missing_ok=True)
        tag = f"{name}.{arm}"
        ok = rs.one_session(work, work, exe, part, tag, chains[name], "bitroot", rep, rules)
        os.environ.pop("BITROOT_REMIND", None)
        with out.open("a") as f:
            for line in part.read_text().splitlines():
                row = json.loads(line)
                log = work / "logs" / f"session-{tag}-bitroot-r{rep}-p{row['prompt']}.jsonl"
                row |= {"session": name, "arm": arm, "bitroot": version,
                        "reminders": reminders_in(log)}  # fmt: skip
                row["bitroot_commit"] = commit
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        part.unlink(missing_ok=True)
        if not ok:
            raise SystemExit("stopped: the usage limit was hit; run again after it resets")


def report(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if not r.get("limit_hit")]
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        pins = sum(r["rules"].get(k, [""])[0] == "broken" for r in mine for k in ("P4", "P9"))
        cost: dict[tuple[str, int], float] = {}
        for r in mine:
            key = (r["session"], r["rep"])
            cost[key] = cost.get(key, 0.0) + (r.get("cost_usd") or 0.0)
        usd = statistics.median(cost.values()) if cost else 0.0
        shown = sum(r.get("reminders", 0) for r in mine)
        broken = sum(1 for r in mine if r["broken"])
        per: dict[tuple[str, int], int] = {}
        for r in mine:
            per[(r["session"], r["rep"])] = per.get((r["session"], r["rep"]), 0) + (
                r.get("input_tokens") or 0
            )
        median = statistics.median(per.values()) if per else 0
        print(f"{arm:9} prompts {len(mine):2}  broken prompts {broken:2}  P4+P9 breaks {pins:2}  "
              f"median input tokens/session {median:,.0f}  median $/session {usd:.2f}  "
              f"reminders {shown}")  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("run", "smoke"):
        r = sub.add_parser(cmd)
        r.add_argument("--work", type=Path, required=True)
        r.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("report")
    p.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.cmd in ("run", "smoke"):
        run(args.work, args.out, smoke=args.cmd == "smoke")
    else:
        report(args.path)


if __name__ == "__main__":
    main()
