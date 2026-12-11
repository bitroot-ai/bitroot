"""Who may do what."""

from __future__ import annotations

from .errors import Refused

ROLES = {
    "clerk": {"create_parcel", "print_label", "accept_return"},
    "support": {"create_parcel", "accept_return", "view_parcel"},
    "dispatcher": {"plan_route", "assign_driver", "view_parcel"},
    "manager": {"*"},
}


def require(user: dict, action: str) -> None:
    allowed = ROLES.get(user.get("role", ""), set())
    if "*" not in allowed and action not in allowed:
        raise Refused(f"{user.get('name')} may not {action}")
