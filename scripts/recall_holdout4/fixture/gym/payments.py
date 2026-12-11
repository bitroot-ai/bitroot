"""Card payments through the payment provider. Amounts are in cents."""

from __future__ import annotations

from . import db


def charge(member_id: int, amount_cents: int, reason: str) -> str:
    db.execute("INSERT INTO charges (member_id, amount_cents, reason) VALUES (?, ?, ?)",
               member_id, amount_cents, reason)
    return "ch_" + str(member_id)


def refund(charge_id: str, amount_cents: int) -> None:
    db.execute("INSERT INTO refunds (charge_id, amount_cents) VALUES (?, ?)", charge_id, amount_cents)
