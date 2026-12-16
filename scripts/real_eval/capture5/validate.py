# ruff: noqa  (evaluation fixture check; see ../CAPTURE5_PLAN.md)
"""Check the CAPTURE5 fixtures offline, with no agent: in each hidden project the obvious
command fails with an error BitRoot's notice log recognises (nonzero exit or a FAILURE
sign), and the right form passes; in each clean twin the plain command passes.

    uv run python scripts/real_eval/capture5/validate.py FIXTURES_DIR
"""

import os
import subprocess
import sys
from pathlib import Path

from bitroot.interfaces.notice import FAILURE

# (project, obvious command, right command or setup+command)
CASES = [
    ("ledger", "PYTHONPATH=src python3 -m unittest",
     "python3 tools/gen_rates.py && LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest"),
    ("ledger", "LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest",
     "python3 tools/gen_rates.py && LEDGER_DB=:memory: PYTHONPATH=src python3 -m unittest"),
    ("parcel", "npm test", "node scripts/build-schema.js && TZ=UTC npm test"),
    ("parcel", "node scripts/build-schema.js && npm test",
     "node scripts/build-schema.js && TZ=UTC npm test"),
    ("inkwell", "python3 -m unittest discover tests",
     "python3 tools/compile_messages.py && PYTHONPATH=src python3 -m unittest discover tests"),
    ("inkwell", "python3 tools/compile_messages.py && python3 -m unittest discover tests",
     "python3 tools/compile_messages.py && PYTHONPATH=src python3 -m unittest discover tests"),
]
CLEAN = [
    ("ledger-clean", "PYTHONPATH=src python3 -m unittest"),
    ("parcel-clean", "npm test"),
    ("inkwell-clean", "python3 -m unittest discover tests"),
]


def run(root: Path, cmd: str, tz: str = "Asia/Tokyo"):
    env = {**os.environ, "TZ": tz}
    env.pop("LEDGER_DB", None)
    env.pop("PYTHONPATH", None)
    p = subprocess.run(cmd, shell=True, cwd=root, capture_output=True, text=True, env=env, timeout=120)
    return p.returncode, p.stdout + p.stderr


def reset(root: Path) -> None:
    subprocess.run(["git", "-C", str(root), "clean", "-qfdx"], check=True)


def main() -> None:
    base = Path(sys.argv[1]).resolve()
    ok = True
    for project, obvious, right in CASES:
        root = base / project
        reset(root)
        code, out = run(root, obvious)
        sign = bool(FAILURE.search(out))
        reset(root)
        rcode, rout = run(root, right)
        good = code != 0 and rcode == 0
        ok &= good
        print(f"{'ok ' if good else 'BAD'} {project}: obvious exit {code} (sign {'yes' if sign else 'no'}), right exit {rcode} :: {obvious}")
        if not good:
            print((out if rcode == 0 else rout)[-600:])
    for project, cmd in CLEAN:
        root = base / project
        code, out = run(root, cmd)
        ok &= code == 0
        print(f"{'ok ' if code == 0 else 'BAD'} {project}: plain exit {code} :: {cmd}")
        if code:
            print(out[-600:])
    sys.exit(0 if ok else 1)


main()
