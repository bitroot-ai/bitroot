"""Capture evaluation: does asking the agent once when it stops get its lessons saved?

Plan and pre-registration: scripts/real_eval/CAPTURE_PLAN.md (ADR 0068). It reuses the
memory evaluation's runner (real_eval_memory.py) unchanged, with:

- the held-out pairs (``pairs_capture.json``) on BlueBottleCap, or the development pairs
  with ``--dev``;
- a BitRoot wheel with the stop hook, and ``BITROOT_CAPTURE=ask``;
- the ``Stop`` hook added to T1 sessions only (T2 sessions are as in ADR 0065);
- ``--control``: T1 only, without the stop hook, for the token bar (use its own --work).

    uv run python scripts/real_eval_capture.py run --work DIR --out FILE --wheel W --sha S
    DIR/tool/bitroot/bin/python scripts/real_eval_capture.py run ... (same arguments)
    DIR/tool/bitroot/bin/python scripts/real_eval_capture.py report FILE
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "real_eval"))
import real_eval as pilot
import real_eval_import as imp
import real_eval_memory as mem
from checks_capture import CHECKS as CAPTURE_CHECKS
from checks_capture2 import CHECKS as CAPTURE2_CHECKS
from checks_memory import CHECKS as MEMORY_CHECKS

pilot.SOURCES["bluebottlecap"] = (Path.home() / "Projects" / "BlueBottleCap-Saas", "5b2bce9")
_run_claude = imp.run_claude


def _with_stop_hook(
    tree: Path, task: dict[str, Any], condition: str, link: dict[str, Any] | None, log: Path
) -> dict[str, Any]:
    """The frozen command, with the Stop hook added for T1 sessions."""
    if link is None or not task.get("t1"):
        return _run_claude(tree, task, condition, link, log)
    real_dumps = json.dumps

    def dumps(obj: Any, *args: Any, **kwargs: Any) -> str:
        if isinstance(obj, dict) and "hooks" in obj and "UserPromptSubmit" in obj["hooks"]:
            obj = {**obj, "hooks": {**obj["hooks"], "Stop": obj["hooks"]["UserPromptSubmit"]}}
        return real_dumps(obj, *args, **kwargs)

    imp.json.dumps = dumps  # type: ignore[assignment]
    try:
        return _run_claude(tree, task, condition, link, log)
    finally:
        imp.json.dumps = real_dumps  # type: ignore[assignment]


def configure(
    wheel: Path,
    sha: str,
    version: str,
    dev: bool,
    control: bool,
    pairs: str = "pairs_capture.json",
    capture: str = "ask",
    cold_only: bool = False,
) -> None:
    mem.WHEEL, mem.WHEEL_SHA256, mem.BITROOT_VERSION = wheel.name, sha, version
    if not dev:
        mem.PAIRS_FILE = pilot.SUITE / pairs
    mem.CHECKS = {**MEMORY_CHECKS, **CAPTURE_CHECKS, **CAPTURE2_CHECKS}
    os.environ["BITROOT_CAPTURE"] = "off" if control else capture
    if cold_only:
        mem.order = lambda pair_id, rep: ["cold"]
        return
    if control:
        mem.order = lambda pair_id, rep: ["t1"]
        return

    def run_claude(tree: Path, task: dict[str, Any], *rest: Any) -> dict[str, Any]:
        pair = next(p for p in mem.pairs() if p["id"] == task["id"])
        return _with_stop_hook(tree, {**task, "t1": task["task"] == pair["t1"]}, *rest)

    imp.run_claude = run_claude


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--wheel", type=Path, required=True, help="copied into --work")
    r.add_argument("--sha", required=True)
    r.add_argument("--version", required=True)
    r.add_argument("--reps", type=int, default=mem.REPS)
    r.add_argument("--only", nargs="*")
    r.add_argument("--dev", action="store_true", help="the development pairs (ADR 0065)")
    r.add_argument("--control", action="store_true", help="T1 only, no stop hook")
    r.add_argument("--pairs", default="pairs_capture.json", help="pairs file in real_eval/")
    r.add_argument("--capture", default="ask", help="BITROOT_CAPTURE for T1 (ask, listen)")
    r.add_argument("--cold-only", action="store_true", help="pilot: T2 cold runs only")
    p = sub.add_parser("report")
    p.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.cmd == "report":
        mem.report(args.file)
        return
    args.work.mkdir(parents=True, exist_ok=True)
    target = args.work / args.wheel.name
    if not target.exists():
        target.write_bytes(args.wheel.read_bytes())
    configure(
        args.wheel, args.sha, args.version, args.dev, args.control,
        args.pairs, args.capture, args.cold_only,
    )  # fmt: skip
    mem.run(args.work, args.out, args.reps, set(args.only) if args.only else None)


if __name__ == "__main__":
    main()
