from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from bitroot.config import HOME_ENV_VAR, Settings
from bitroot.core import Core


@pytest.fixture
def bitroot_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolated BITROOT_HOME so tests never touch the developer's real data."""
    home = tmp_path / "bitroot-home"
    monkeypatch.setenv(HOME_ENV_VAR, str(home))
    return home


@pytest.fixture
def core(bitroot_home: Path) -> Iterator[Core]:
    with Core.open(Settings(home=bitroot_home)) as c:
        yield c


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "sample-repo"
    (path / "src").mkdir(parents=True)
    (path / "src" / "main.py").write_text("print('hi')\n")
    return path


@pytest.fixture(autouse=True)
def isolated_agent_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Never let a test touch any agent's real settings (~/.claude, ~/.codex, ~/.cursor
    and the rest). Returns the Claude Code folder; Codex's is ``codex_home``."""
    config = tmp_path_factory.mktemp("claude-config")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(config))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path_factory.mktemp("codex-home")))
    # Gemini, Cursor, Windsurf and OpenCode keep settings under the home folder.
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path_factory.mktemp("copilot-home")))
    return config


@pytest.fixture
def codex_home() -> Path:
    return Path(os.environ["CODEX_HOME"])
