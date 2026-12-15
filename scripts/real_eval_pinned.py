"""Pinned-rules pilot: the Plane half of the long-session evaluation, run on the current
BitRoot build with and without P4 and P9 pinned. Plan: real_eval/PINNED_PLAN.md.

Reuses the session evaluation's tasks, rules, checks, prompt, model and pinned Claude
Code unchanged; only the BitRoot build differs from it (the current checkout instead of
the frozen 0.1.0b15 wheel), and both arms here use the same build.

    uv run python scripts/real_eval_pinned.py run --work S --out FILE
    uv run python scripts/real_eval_pinned.py report FILE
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
ARMS = ("unpinned", "pinned")
PINS = (
    "Views that change an issue record it with issue_activity.delay",
    "UI primitives come from @makeplane/propel and @plane/blocks",
)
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


def pin(exe: str, tree: Path, work: Path) -> None:
    env = os.environ | {"HOME": str(work / "fake-home"), "BITROOT_HOME": str(work / "home")}
    listed = subprocess.run([exe, "memory", "list", "--json"], cwd=tree, env=env,
                            capture_output=True, text=True, check=True).stdout  # fmt: skip
    data = json.loads(listed)
    if not isinstance(data, list):
        data = next(v for v in data.values() if isinstance(v, list))
    items = data
    for title in PINS:
        ids = [m["id"] for m in items if m["title"].endswith(": " + title)]
        if len(ids) != 1:
            raise SystemExit(f"expected one imported rule titled {title!r}, found {len(ids)}")
        subprocess.run([exe, "memory", "pin", ids[0]], cwd=tree, env=env, check=True,
                       capture_output=True)  # fmt: skip


def run(work: Path, out: Path) -> None:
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
    frozen_setup = imp.setup_bitroot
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
    for rep in range(1, REPS + 1):
        for name in SESSIONS:
            for arm in ARMS if (rep + SESSIONS.index(name)) % 2 else ARMS[::-1]:
                if (name, arm, rep) in done:
                    continue

                def setup(exe_: str, tree: Path, home: Path, fake: Path, arm: str = arm) -> Any:
                    link = frozen_setup(exe_, tree, home, fake)
                    if arm == "pinned":
                        pin(exe_, tree, work)
                    return link

                imp.setup_bitroot = setup
                part = out.with_suffix(".part")
                part.unlink(missing_ok=True)
                tag = f"{name}.{arm}"
                ok = rs.one_session(work, work, exe, part, tag, chains[name], "bitroot", rep, rules)
                with out.open("a") as f:
                    for line in part.read_text().splitlines():
                        row = json.loads(line)
                        row |= {"session": name, "arm": arm, "bitroot": version}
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
        broken = sum(1 for r in mine if r["broken"])
        per: dict[tuple[str, int], int] = {}
        for r in mine:
            per[(r["session"], r["rep"])] = per.get((r["session"], r["rep"]), 0) + (
                r.get("input_tokens") or 0
            )
        median = statistics.median(per.values()) if per else 0
        print(f"{arm:9} prompts {len(mine):2}  broken prompts {broken:2}  P4+P9 breaks {pins:2}  "
              f"median input tokens/session {median:,.0f}")  # fmt: skip


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("report")
    p.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.cmd == "run":
        run(args.work, args.out)
    else:
        report(args.path)


if __name__ == "__main__":
    main()
