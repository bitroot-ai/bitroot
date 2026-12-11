from . import db, ids
from .errors import InvalidOrder, NotFound
from .log import get_logger
from .models import Customer

log = get_logger("accounts")


def register(email: str) -> Customer:
    email = email.strip().lower()
    if "@" not in email:
        raise InvalidOrder("invalid email")
    customer = Customer(id=ids.new_id("cus"), email=email)
    db.put("customers", customer.id, customer)
    log.info("customer registered id=%s", customer.id)
    return customer


def find_by_email(email: str) -> Customer:
    email = email.strip().lower()
    for c in db.all_rows("customers"):
        if c.email == email:
            return c
    raise NotFound("customer")


def request_password_reset(email: str) -> str:
    customer = find_by_email(email)
    token = ids.new_id("rst")
    db.put("customers", customer.id, customer)
    return token
