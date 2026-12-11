"""Prescriptions as written by the prescriber."""

from . import db


def get(rx_no: str) -> dict:
    return dict(db.fetch("SELECT * FROM prescriptions WHERE rx_no = ?", rx_no)[0])


def items(rx_no: str) -> list[dict]:
    return [dict(r) for r in db.fetch("SELECT * FROM rx_items WHERE rx_no = ?", rx_no)]


def repeats_left(rx_no: str) -> int:
    return int(get(rx_no)["repeats_left"])


def use_repeat(rx_no: str) -> None:
    db.execute("UPDATE prescriptions SET repeats_left = repeats_left - 1 WHERE rx_no = ?", rx_no)
