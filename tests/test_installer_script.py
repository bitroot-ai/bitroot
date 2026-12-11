"""The hosted installer's template (ADR 0029): two failures found on a real Mac."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parent.parent / "scripts" / "installer" / "install.sh.in"


def test_no_variable_runs_into_a_non_ascii_character() -> None:
    # macOS /bin/sh under a UTF-8 locale reads "$VERSION…" as a variable named
    # "VERSION…", which `set -u` stops on: "VERSION?: unbound variable".
    bad = re.findall(r"\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7f]", TEMPLATE.read_text())
    assert bad == []


def test_uv_is_asked_for_a_python_bitroot_supports() -> None:
    # Without it uv picks the first Python it finds (macOS has 3.9) and refuses.
    assert '--python ">=3.12"' in TEMPLATE.read_text()


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
def test_the_template_parses_in_sh_under_a_utf8_locale() -> None:
    result = subprocess.run(
        ["sh", "-n", str(TEMPLATE)], env={"LANG": "en_US.UTF-8", "PATH": "/usr/bin:/bin"},
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr


def _cleaner() -> str:
    """The installer's line that turns a dragged-in folder into a plain path."""
    text = TEMPLATE.read_text()
    start = text.index('  project="$(printf')
    return text[start : text.index('\n  if [ -z "$project" ]', start)]


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
@pytest.mark.parametrize(
    ("typed", "path"),
    [
        ("/Users/ada/My\\ Project ", "/Users/ada/My Project"),  # Terminal.app drag
        ("'/Users/ada/My Project' ", "/Users/ada/My Project"),  # iTerm2, quoted
        ('"/Users/ada/app"', "/Users/ada/app"),
        ("~/code/app", "/home/ada/code/app"),
        ("/plain/path", "/plain/path"),
    ],
)
def test_a_dragged_folder_becomes_a_plain_path(typed: str, path: str) -> None:
    script = f'project="$1"\n{_cleaner()}\nprintf \'%s\' "$project"'
    result = subprocess.run(
        ["sh", "-c", script, "sh", typed],
        env={"LANG": "en_US.UTF-8", "PATH": "/usr/bin:/bin", "HOME": "/home/ada"},
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert result.stdout == path


def test_setup_asks_only_in_a_terminal_and_can_be_skipped() -> None:
    text = TEMPLATE.read_text()
    assert 'if [ "$SETUP" = 1 ] && (exec </dev/tty) 2>/dev/null; then' in text
    assert "--no-setup" in text
    # every question in the setup part reads the terminal, not the piped script
    setup = text[text.index("# Set up a project now") :]
    reads = re.findall(r"read -r \w+[^\n]*", setup)
    assert reads and all("</dev/tty" in r for r in reads)
    assert '"$bitroot" setup "$project" --agent "$agent" </dev/tty' in text


def _run_template(
    tmp_path: Path, *args: str, uv: str | None = None
) -> subprocess.CompletedProcess[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    if uv is not None:
        stub = bin_dir / "uv"
        stub.write_text(f"#!/bin/sh\n{uv}\n")
        stub.chmod(0o755)
    env = {"HOME": str(tmp_path), "PATH": f"{bin_dir}:/usr/bin:/bin", "LANG": "en_US.UTF-8"}
    return subprocess.run(
        ["sh", str(TEMPLATE), *args], env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, check=False,
    )  # fmt: skip


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
def test_unknown_words_are_rejected(tmp_path: Path) -> None:
    for args in (["foo"], ["--bogus"], ["--agent", "foo"]):
        result = _run_template(tmp_path, *args)
        assert result.returncode == 1, args
        assert "unknown" in result.stderr, args
    assert "unknown" not in _run_template(tmp_path, "--agent", "codex").stderr


@pytest.mark.skipif(shutil.which("sh") is None, reason="no sh")
def test_remove_when_not_installed_says_so(tmp_path: Path) -> None:
    result = _run_template(tmp_path, "--remove", uv='[ "$1 $2" = "tool list" ] && exit 0; exit 2')
    assert result.returncode == 0
    assert "not installed; nothing to remove" in result.stdout
