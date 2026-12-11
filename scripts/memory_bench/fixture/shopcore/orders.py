from . import db, ids
from .errors import InvalidOrder, NotFound
from .log import get_logger
from .models import Item, Order, OrderStatus, Refund

log = get_logger("orders")


def create_order(customer_email: str, items: list[Item]) -> Order:
    if not items:
        raise InvalidOrder("an order needs at least one item")
    total = sum(i.quantity * i.unit_price_cents for i in items)
    order = Order(
        id=ids.new_id("ord"),
        customer_email=customer_email,
        items=items,
        total_cents=total,
    )
    db.put("orders", order.id, order)
    log.info("order created id=%s total=%d", order.id, total)
    return order


def get_order(order_id: str) -> Order:
    order = db.get("orders", order_id)
    if order is None:
        raise NotFound(f"order {order_id}")
    return order


def cancel_order(order_id: str) -> Order:
    order = get_order(order_id)
    if order.status == OrderStatus.PAID:
        raise InvalidOrder("paid orders are refunded, not cancelled")
    order.status = OrderStatus.CANCELLED
    return order


def refund(order_id: str, amount_cents: int) -> Refund:
    order = get_order(order_id)
    if amount_cents > order.total_cents:
        raise InvalidOrder("refund exceeds order total")
    r = Refund(id=ids.new_id("ref"), order_id=order.id, amount_cents=amount_cents)
    db.put("refunds", r.id, r)
    return r
