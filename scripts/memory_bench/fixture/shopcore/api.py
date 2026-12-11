"""HTTP routes. The web layer maps AppError subclasses to their status codes."""

from collections.abc import Callable
from typing import Any

from . import accounts, db, orders
from .money import format_cents

Handler = Callable[..., Any]
ROUTES: dict[tuple[str, str], Handler] = {}


def route(method: str, path: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        ROUTES[(method, path)] = fn
        return fn

    return register


@route("GET", "/orders/{order_id}")
def show_order(order_id: str) -> dict:
    o = orders.get_order(order_id)
    return {"id": o.id, "status": o.status, "total": format_cents(o.total_cents)}


@route("POST", "/orders/{order_id}/cancel")
def cancel(order_id: str) -> dict:
    o = orders.cancel_order(order_id)
    return {"id": o.id, "status": o.status}


@route("GET", "/customers/{email}/orders")
def order_history(email: str) -> dict:
    customer = accounts.find_by_email(email)
    rows = [o for o in db.all_rows("orders") if o.customer_email == customer.email]
    return {"orders": [{"id": o.id, "status": o.status} for o in rows]}


@route("POST", "/password-reset")
def password_reset(email: str) -> dict:
    accounts.request_password_reset(email)
    return {"ok": True}
