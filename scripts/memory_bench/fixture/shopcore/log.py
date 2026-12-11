import logging


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"shopcore.{name}")


def mask_email(email: str) -> str:
    user, _, domain = email.partition("@")
    return f"{user[:1]}***@{domain}"
