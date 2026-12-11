"""Server-rendered pages for customers: event page and checkout."""

from html import escape

from . import events, i18n, orders, seats


def event_page(event_id: int, lang: str = "en") -> str:
    event = events.get(event_id)
    free = seats.free_seats(event_id, event["venue_id"])
    if not free:
        return f"<h1>{escape(event['title'])}</h1><p>{i18n.t('event.sold_out', lang)}</p>"
    return f"<h1>{escape(event['title'])}</h1><p>{len(free)} seats</p>"


def checkout_page(order_id: int, lang: str = "en") -> str:
    order = orders.get(order_id)
    total = orders.total(order_id)
    return (
        f"<h1>{i18n.t('checkout.title', lang)}</h1>"
        f"<form method='post' action='/pay/{escape(order['reference'])}'>"
        f"<p>{i18n.t('checkout.total', lang)}: £{total / 100:.2f}</p>"
        f"<button>{i18n.t('checkout.pay', lang)}</button></form>"
    )
