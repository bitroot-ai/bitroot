"""Charges and refunds to customers' accounts."""

from __future__ import annotations

from . import clock, storage


def charge(account: str, amount_cents: int, reason: str) -> dict:
    return storage.save("charges", {"id": storage.next_id("C"), "account": account,
                                    "amount_cents": amount_cents, "reason": reason,
                                    "at": clock.now().isoformat()})


def refund(account: str, amount_cents: int, reason: str) -> dict:
    return charge(account, -amount_cents, reason)
