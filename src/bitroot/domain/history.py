"""Context queries and agent sessions: who asked BitRoot what, and whether it helped."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Interface(StrEnum):
    MCP = "mcp"
    API = "api"
    CLI = "cli"
    HOOK = "hook"  # added to an agent's prompt by a hook (ADR 0030)


class Rating(StrEnum):
    USEFUL = "useful"  # had what the task needed
    PARTLY = "partly"  # some of it; something important was missing or noise dominated
    NOT_USEFUL = "not_useful"  # the task needed something else


@dataclass(frozen=True, slots=True)
class AgentSession:
    id: str
    interface: Interface
    started_at: datetime
    last_seen_at: datetime
    client_name: str | None = None
    client_version: str | None = None
    writes_allowed: bool = False
    ended_at: datetime | None = None
    tool_calls: int = 0


@dataclass(frozen=True, slots=True)
class ContextItems:
    """What a context package returned, as references (never file contents)."""

    code: list[str] = field(default_factory=list)  # symbol refs: path::Qualified@line
    files: list[str] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)  # memory ids
    related: list[str] = field(default_factory=list)  # path or path::symbol
    routes: list[str] = field(default_factory=list)  # "METHOD /route @ path:line"


@dataclass(frozen=True, slots=True)
class ContextQuery:
    id: str
    project_id: str
    interface: Interface
    task: str
    created_at: datetime
    duration_ms: int
    items: ContextItems
    warnings: int = 0
    session_id: str | None = None
    index_run_id: str | None = None
    rating: Rating | None = None
    rating_note: str | None = None
    rated_by: str | None = None
    rated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ContextQuality:
    """How context packages have fared in real use. Ratings are opinions of whoever
    gave them; unrated queries say nothing about quality."""

    queries: int
    by_interface: dict[str, int]
    rated: int
    ratings: dict[str, int]  # rating -> count
    useful_share: float | None  # useful / rated; None when nothing is rated
    median_ms: int | None
    sessions: int  # distinct agent sessions that asked
    not_useful_tasks: list[str] = field(default_factory=list)  # recent, to learn from
