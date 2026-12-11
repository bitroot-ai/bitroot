"""One thread that owns the Core, for interfaces that serve requests concurrently.

The Core holds one SQLite connection, which must stay on the thread that opened it.
Async servers (the MCP server, the HTTP API) submit every Core call to this worker, so
calls are serialised (SQLite would serialise writes anyway) and the relationship graph
cache stays warm between requests.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

from bitroot.config import Settings
from bitroot.core import Core

T = TypeVar("T")


class CoreWorker:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bitroot-core")
        self._core: Core | None = None

    def _get(self) -> Core:  # only ever called on the worker thread
        if self._core is None:
            self._core = Core.open(self._settings)
        return self._core

    async def call(self, fn: Callable[[Core], T]) -> T:
        """Run ``fn`` on the worker thread. ``BitrootError`` propagates unchanged."""

        def run() -> T:
            return fn(self._get())

        return await asyncio.wrap_future(self._executor.submit(run))

    def call_sync(self, fn: Callable[[Core], T]) -> T:
        """Run ``fn`` on the worker thread and wait (from a non-async thread)."""
        return self._executor.submit(lambda: fn(self._get())).result()

    def close(self) -> None:
        def shutdown() -> None:
            if self._core is not None:
                self._core.close()
                self._core = None

        self._executor.submit(shutdown).result()
        self._executor.shutdown(wait=True)
