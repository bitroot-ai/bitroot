"""Who may do what."""

from __future__ import annotations

from .errors import Forbidden

ROLES = {
    "admin": {"patients.read", "patients.write", "patients.forget", "appointments.write",
              "invoices.write", "reports.read"},
    "reception": {"patients.read", "patients.write", "appointments.write"},
    "practitioner": {"patients.read", "appointments.write"},
}


def require(user: dict, permission: str) -> None:
    if permission not in ROLES.get(user.get("role", ""), set()):
        raise Forbidden(permission)
