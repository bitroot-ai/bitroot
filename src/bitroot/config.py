"""Runtime settings: where BitRoot keeps its local data.

All BitRoot state lives under one "home" directory, defaulting to ``~/.bitroot``
and overridable with the ``BITROOT_HOME`` environment variable (e.g. to place it
on an external SSD). BitRoot never writes into the repositories it analyses.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

HOME_ENV_VAR = "BITROOT_HOME"
HISTORY_ENV_VAR = "BITROOT_HISTORY"  # "off" stops recording context queries and sessions
# "off": agents' reads (hook, MCP) do not refresh the index first (Core.refresh_before_reading)
AUTO_REFRESH_ENV_VAR = "BITROOT_AUTO_REFRESH"
_OFF = {"off", "0", "false", "no"}
DATABASE_FILENAME = "bitroot.db"


@dataclass(frozen=True, slots=True)
class Settings:
    home: Path
    record_history: bool = True  # keep a local log of context queries and agent sessions
    auto_refresh: bool = True  # agents' reads bring the index up to date first

    @property
    def database_path(self) -> Path:
        return self.home / DATABASE_FILENAME

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        raw = env.get(HOME_ENV_VAR)
        home = Path(raw).expanduser() if raw else Path.home() / ".bitroot"
        history = env.get(HISTORY_ENV_VAR, "").strip().lower() not in _OFF
        refresh = env.get(AUTO_REFRESH_ENV_VAR, "").strip().lower() not in _OFF
        return cls(home=home.resolve(), record_history=history, auto_refresh=refresh)
