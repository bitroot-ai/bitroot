"""Membership plans: monthly, ten-visit cards, off-peak."""

from __future__ import annotations

from . import db, payments

PLANS = {"monthly": 4900, "off_peak": 3500, "ten_visits": 9000}


def active_plan(member_id: int) -> dict | None:
    rows = db.fetch(
        "SELECT * FROM memberships WHERE member_id = ? AND ends_on >= date('now') "
        "AND frozen = 0", member_id,
    )
    return dict(rows[0]) if rows else None


def renew(member_id: int, plan: str) -> None:
    payments.charge(member_id, PLANS[plan], reason=f"renew {plan}")
    db.execute("UPDATE memberships SET ends_on = date(ends_on, '+1 month') WHERE member_id = ?",
               member_id)


def freeze(member_id: int, weeks: int) -> None:
    db.execute("UPDATE memberships SET frozen = 1, frozen_weeks = ? WHERE member_id = ?",
               weeks, member_id)
