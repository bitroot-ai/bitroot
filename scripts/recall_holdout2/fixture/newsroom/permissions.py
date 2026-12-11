"""Roles: reporter, editor, moderator, admin."""

from __future__ import annotations

from .errors import NotAllowed

GRANTS = {
    "reporter": {"draft"},
    "editor": {"draft", "publish", "edit_published", "retract"},
    "moderator": {"moderate"},
    "admin": {"draft", "publish", "edit_published", "retract", "moderate", "push"},
}


def require(user: dict, action: str) -> None:
    if action not in GRANTS.get(user.get("role", ""), set()):
        raise NotAllowed(action)
