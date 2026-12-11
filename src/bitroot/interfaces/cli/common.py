"""Helpers shared by every CLI command module."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from bitroot.config import Settings
from bitroot.core import Core
from bitroot.domain.errors import BitrootError, StorageError
from bitroot.domain.serialization import to_jsonable
from bitroot.storage.database import storage_problem

JsonOption = Annotated[bool, typer.Option("--json", help="Emit machine-readable JSON.")]
PathArgument = Annotated[
    Path, typer.Argument(help="Repository path (defaults to the current directory).")
]


@contextmanager
def open_core(as_json: bool) -> Iterator[Core]:
    """Open the Core and translate expected errors into clean CLI failures."""
    try:
        with Core.open() as core:
            yield core
    except sqlite3.DatabaseError as exc:
        problem = storage_problem(Settings.from_env().database_path, exc)
        if problem is None:
            raise
        _fail(as_json, StorageError(problem))
        raise typer.Exit(code=1) from exc
    except BitrootError as exc:
        _fail(as_json, exc)
        raise typer.Exit(code=1) from exc


def _fail(as_json: bool, exc: BitrootError) -> None:
    if as_json:
        typer.echo(json.dumps({"error": {"code": exc.code, "message": exc.message}}))
    else:
        typer.secho(f"Error: {exc.message}", fg=typer.colors.RED, err=True)


def emit(as_json: bool, payload: Any, render: Callable[[], None]) -> None:
    if as_json:
        typer.echo(json.dumps(to_jsonable(payload), indent=2))
    else:
        render()


def when(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")


def format_counts(counts: dict[str, int], limit: int | None = None) -> str:
    items = list(counts.items())
    shown = items[:limit] if limit else items
    text = ", ".join(f"{name.replace('_', ' ')} {n:,}" for name, n in shown)
    if limit and len(items) > limit:
        text += f", +{len(items) - limit} more"
    return text
