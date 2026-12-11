"""E-tickets: what the customer shows at the door."""

import hashlib
import hmac

from . import db, qr

SECRET = b"set-from-environment"


def signature(ticket_id: int) -> str:
    return hmac.new(SECRET, str(ticket_id).encode(), hashlib.sha256).hexdigest()[:16]


def code_svg(ticket_id: int) -> str:
    payload = f"{ticket_id}:{signature(ticket_id)}".encode()
    return qr.to_svg(qr.encode(payload))


def void(ticket_id: int) -> None:
    db.execute("UPDATE tickets SET voided = 1 WHERE id = ?", ticket_id)
