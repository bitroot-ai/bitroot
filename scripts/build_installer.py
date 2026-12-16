"""Build the package and the hosted installer for the website (ADR 0029).

    uv run python scripts/build_installer.py

Writes site/dl/<sha256 prefix>/<wheel> (older builds there are removed) and site/install.sh, with
the wheel's version and SHA-256 filled in. Deploy the site afterwards.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
TEMPLATE = ROOT / "scripts" / "installer" / "install.sh.in"


def main() -> None:
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(
            ["uv", "build", "--wheel", "--out-dir", out, "--quiet"], cwd=ROOT, check=True
        )
        (wheel,) = Path(out).glob("bitroot_ai-*.whl")
        digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        # Each build gets its own folder, so a cached older package can never be
        # served for a newer installer.
        dl = SITE / "dl"
        shutil.rmtree(dl, ignore_errors=True)
        target = dl / digest[:16] / wheel.name
        target.parent.mkdir(parents=True)
        shutil.copy2(wheel, target)
    version = target.name.split("-")[1]
    script = (
        TEMPLATE.read_text()
        .replace("__VERSION__", version)
        .replace("__WHEEL__", target.name)
        .replace("__SHA256__", digest)
        .replace("__URL_PATH__", target.relative_to(SITE).as_posix())
    )
    installer = SITE / "install.sh"
    installer.write_text(script)
    installer.chmod(0o755)
    print(f"{target.relative_to(ROOT)}  {target.stat().st_size:,} bytes  sha256 {digest}")
    print(f"{installer.relative_to(ROOT)}  for version {version}")


if __name__ == "__main__":
    main()
