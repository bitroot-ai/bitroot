"""Spot-check symbol extraction against the source by an independent regex count.

For each chosen file, compares the names Bitroot stored with the names a simple
line-based regex finds for the language's declarations (top-level and class members).
The regex is a rough second opinion, not ground truth: disagreements are listed so a
person can read the file and decide which side is wrong.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BENCH, home, repo_path, write_json

FILES = {
    "polar": [
        "server/polar/checkout/service.py",
        "server/polar/auth/dependencies.py",
        "server/polar/subscription/repository.py",
        "server/polar/app.py",
    ],
    "excalidraw": [
        "packages/element/src/mutateElement.ts",
        "packages/excalidraw/actions/actionDeleteSelected.tsx",
        "packages/excalidraw/scene/Renderer.ts",
        "excalidraw-app/collab/Collab.tsx",
    ],
    "nest": [
        "packages/core/injector/injector.ts",
        "packages/core/router/router-explorer.ts",
        "packages/common/decorators/core/injectable.decorator.ts",
        "packages/core/nest-factory.ts",
    ],
    "halo": [
        "ui/src/stores/role.ts",
        "ui/src/router/process-bar.ts",
        "application/src/main/java/run/halo/app/core/user/service/DefaultRoleService.java",
    ],
    "ripgrep": ["crates/core/main.rs"],
}
# Top-level declarations only (column 0): local variables would swamp a line regex.
PY = re.compile(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)")
TS = re.compile(
    r"^(?:export\s+)?(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:function\*?|class|interface|type|enum|const|let)\s+([A-Za-z_$][\w$]*)"
)
JAVA = re.compile(r"^(?:public\s+|final\s+|abstract\s+)*(?:class|interface|enum|record)\s+(\w+)")
RS = re.compile(
    r"^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait|const|static|type|mod)\s+(\w+)"
)


def regex_names(path: Path) -> set[str]:
    text = path.read_text(errors="replace")
    rx = {".py": PY, ".java": JAVA, ".rs": RS}.get(path.suffix, TS)
    names = set()
    for line in text.splitlines():
        m = rx.match(line)
        if m:
            names.add(next(g for g in m.groups() if g))
    return names - {"if", "for", "while", "switch", "catch", "return", "constructor", "super"}


def main() -> None:
    out = {}
    for name, files in FILES.items():
        con = sqlite3.connect(home(name) / "bitroot.db")
        for f in files:
            stored = {
                n
                for (n, q) in con.execute(
                    "SELECT name, qualified_name FROM symbols WHERE path = ?", (f,)
                )
                if "." not in q
            }  # top-level only, like the regex
            st = con.execute(
                "SELECT language, parse_status FROM files WHERE path = ?", (f,)
            ).fetchone()
            found = regex_names(repo_path(name) / f)
            out[f"{name}:{f}"] = {
                "language_status": st,
                "bitroot": len(stored),
                "regex": len(found),
                "regex_only": sorted(found - stored)[:20],
                "bitroot_only": sorted(stored - found)[:20],
            }
            print(
                name,
                f,
                st,
                len(stored),
                len(found),
                "regex_only:",
                sorted(found - stored)[:8],
                "bitroot_only:",
                sorted(stored - found)[:8],
            )
    write_json(BENCH / "realworld-spotcheck.json", out)


if __name__ == "__main__":
    main()
