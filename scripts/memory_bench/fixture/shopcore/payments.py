from typing import Protocol

from .errors import PaymentFailed
from .log import get_logger
from .models import Order, OrderStatus

log = get_logger("payments")


class Gateway(Protocol):
    def create_charge(self, amount_cents: int, reference: str, key: str) -> dict: ...


def charge(gateway: Gateway, order: Order, idempotency_key: str) -> None:
    resp = gateway.create_charge(order.total_cents, order.id, idempotency_key)
    if resp.get("status") != "succeeded":
        log.warning("charge failed order=%s", order.id)
        raise PaymentFailed(resp.get("error", "declined"))
    order.status = OrderStatus.PAID
