"""The acceptance harness itself: it must pass on a sound repository, never write into
the repository, and fail loudly when its evidence does not hold."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bitroot.acceptance import Outcome, run_acceptance
from bitroot.interfaces.cli.app import app

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

FILES = {
    "billing/price.py": (
        "from billing.tax import tax_rate\n\n\n"
        "def compute_price(amount):\n"
        '    """Compute the final price including tax for an order."""\n'
        "    return amount * (1 + tax_rate())\n"
    ),
    "billing/tax.py": (
        "def tax_rate():\n"
        '    """Return the sales tax rate applied to every order."""\n'
        "    return 0.2\n"
    ),
    "billing/__init__.py": "",
    "shop/cart.py": (
        "from billing.price import compute_price\n\n\n"
        "class ShoppingCart:\n"
        '    """Holds the items a customer intends to buy."""\n\n'
        "    def total(self, amount):\n"
        "        return compute_price(amount)\n"
    ),
    "web/app.ts": (
        "import { formatMoney } from './money';\n\n"
        "export function renderTotal(total: number): string {\n"
        "  return formatMoney(total);\n"
        "}\n"
    ),
    "web/money.ts": (
        "export function formatMoney(value: number): string {\n"
        "  return `$${value.toFixed(2)}`;\n"
        "}\n"
    ),
    "logo.png": "\x89PNG\r\n\x1a\n\0\0binary",
}


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    git(tmp_path, "init", "-q", "-b", "main", str(root))
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    for i, (rel, text) in enumerate(FILES.items()):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
        git(root, "add", rel)
        git(root, "commit", "-q", "-m", f"Add {rel} for computing order totals {i}")
    return root


def digest(root: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(str(path.relative_to(root)).encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def test_sound_repository_passes_and_is_left_untouched(shop: Path, tmp_path: Path) -> None:
    before = digest(shop)
    report = run_acceptance(shop, tmp_path / "home")
    assert digest(shop) == before
    failed = [(c.name, c.detail) for c in report.checks if c.outcome is Outcome.FAILED]
    assert failed == []
    assert report.passed
    names = {c.name: c for c in report.checks}
    assert names["every candidate file accounted for"].metrics["skipped_by_rule"] == 1
    assert names["relationships backed by source"].metrics["backed_share"] == 1.0
    assert names["retrieval relevance"].outcome is Outcome.MEASURED
    assert "grep_baseline" in names["retrieval relevance"].metrics
    steps = [c.step for c in report.checks]
    for step in ("1 register", "2 index", "4 memory", "5 context", "6 reopen", "7 return"):
        assert step in steps
    assert names["edits flag anchored knowledge"].outcome is Outcome.PASSED


def test_a_broken_index_fails_the_hash_check(
    shop: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import bitroot.acceptance as acceptance

    real = acceptance._index

    def corrupting(core, root, state):  # type: ignore[no-untyped-def]
        result = real(core, root, state)
        state["files"] = {
            p: f.__class__(**{**{s: getattr(f, s) for s in f.__slots__}, "content_hash": "0" * 64})
            for p, f in state["files"].items()
        }
        return result

    monkeypatch.setattr(acceptance, "_index", corrupting)
    report = run_acceptance(shop, tmp_path / "home")
    hashes = next(c for c in report.checks if c.name.startswith("stored hashes"))
    assert hashes.outcome is Outcome.FAILED
    assert not report.passed


def test_missing_repository_fails_cleanly(tmp_path: Path) -> None:
    report = run_acceptance(tmp_path / "nowhere", tmp_path / "home")
    assert not report.passed
    assert len(report.checks) == 1


def test_cli_reports_json_and_exit_code(shop: Path, tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["acceptance", str(shop), "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data[0]["passed"] is True
    bad = runner.invoke(app, ["acceptance", str(tmp_path / "nowhere")])
    assert bad.exit_code == 1
    assert "FAIL" in bad.output


def test_evidence_accepts_split_module_imports() -> None:
    from bitroot.acceptance import _named
    from bitroot.domain.relationships import RelationKind

    window = "from bitroot.storage import database\n"
    assert _named("bitroot.storage.database", window, RelationKind.IMPORTS)
    assert not _named("bitroot.storage.index", window, RelationKind.IMPORTS)
    assert not _named("bitroot.storage.database", window, RelationKind.CALLS)
