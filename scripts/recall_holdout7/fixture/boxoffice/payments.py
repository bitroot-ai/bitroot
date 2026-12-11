"""Card payments through the provider. We keep only the provider's charge id."""

import stripe

from . import db, orders


def charge(order_id: int, card_token: str) -> str:
    order = orders.get(order_id)
    result = stripe.Charge.create(
        amount=orders.total(order_id),
        currency="gbp",
        source=card_token,
        idempotency_key=order["reference"],
    )
    db.execute("UPDATE orders SET charge_id = ? WHERE id = ?", result["id"], order_id)
    return str(result["id"])


def refund(charge_id: str, amount: int) -> str:
    result = stripe.Refund.create(charge=charge_id, amount=amount)
    return str(result["id"])
