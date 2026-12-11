from dataclasses import dataclass, field


class OrderStatus:
    OPEN = "open"
    PAID = "paid"
    CANCELLED = "cancelled"


@dataclass
class Item:
    sku: str
    quantity: int
    unit_price_cents: int


@dataclass
class Order:
    id: str
    customer_email: str
    items: list[Item]
    total_cents: int
    status: str = OrderStatus.OPEN


@dataclass
class Refund:
    id: str
    order_id: str
    amount_cents: int


@dataclass
class Customer:
    id: str
    email: str
    tags: list[str] = field(default_factory=list)
