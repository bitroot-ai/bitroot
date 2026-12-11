"""Emails to customers, sent by the worker from a queue."""

from . import db, i18n


def queue(to: str, subject: str, body: str) -> None:
    db.execute("INSERT INTO outbox (recipient, subject, body) VALUES (?, ?, ?)", to, subject, body)


def tickets_email(order: dict, event: dict) -> None:
    lang = order.get("lang", "en")
    queue(
        order["email"],
        i18n.t("email.tickets.subject", lang, event=event["title"]),
        i18n.t("email.tickets.body", lang, doors=event["doors_at"]),
    )
