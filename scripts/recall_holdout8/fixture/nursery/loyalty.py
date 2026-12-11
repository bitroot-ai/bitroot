"""Loyalty cards and points."""


def points_for(total: int) -> int:
    return total // 100


def card_holder(conn, card_no: str):
    return conn.execute("SELECT name, email, joined FROM cards WHERE card_no = ?", (card_no,)).fetchone()
